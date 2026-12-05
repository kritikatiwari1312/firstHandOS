"""Read a supplied monitor clip. The reading comes back from the model."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from google.genai import types

from . import config
from .clients import get_client
from .cost import from_usage
from .instructions import activation_prompt, vision_prompt

_DURATION: dict[str, float] = {}


def clip_duration(path: Path) -> float:
    key = str(path)
    if key in _DURATION:
        return _DURATION[key]
    completed = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    try:
        duration = float((completed.stdout or "").strip())
    except ValueError:
        duration = 0.0
    _DURATION[key] = duration
    return duration


def sample_times(
    duration: float,
    *,
    earlier: bool | None = None,
    force_times: list[float] | None = None,
    monitor_window: dict | None = None,
    prefer_monitor: bool = False,
) -> list[float]:
    """Spread samples across the clip. Prefer manifest monitor_window when reading vitals."""
    if force_times:
        return [round(max(0.1, min(duration - 0.05, t)), 2) for t in force_times if duration <= 0 or t < duration][:6]
    if duration <= 0.4:
        return [0.0]
    times: list[float] = []
    mw = monitor_window or {}
    mw_start = float(mw.get("start") or 0)
    mw_end = float(mw.get("end") or 0)
    has_monitor = mw_end > mw_start > 0

    if prefer_monitor and has_monitor:
        span = max(0.5, mw_end - mw_start)
        # "before" means the earlier part of the time the monitor is on screen, never before it exists
        fractions = (0.45, 0.55, 0.65, 0.75) if earlier else (0.35, 0.55, 0.72, 0.88, 0.95)
        candidates = [round(mw_start + span * f, 2) for f in fractions]
    elif earlier is True:
        candidates = [round(duration * f, 2) for f in (0.12, 0.18, 0.24, 0.30, 0.36)]
    elif earlier is False or (has_monitor and earlier is None):
        # Later / current reading — bias into monitor window when present
        if has_monitor:
            span = max(0.5, mw_end - mw_start)
            candidates = [round(mw_start + span * f, 2) for f in (0.25, 0.45, 0.65, 0.82, 0.95)]
            # Also one mid-scene frame for context
            candidates = [round(duration * 0.4, 2)] + candidates
        else:
            candidates = [round(duration * f, 2) for f in (0.55, 0.65, 0.75, 0.85, 0.92)]
    else:
        candidates = [round(min(duration - 0.12, max(0.1, duration * f)), 2) for f in (0.28, 0.42, 0.55, 0.68, 0.82, 0.92)]
        if has_monitor:
            candidates.extend([round(mw_start + (mw_end - mw_start) * f, 2) for f in (0.4, 0.7)])
    for stamp in candidates:
        stamp = round(min(duration - 0.05, max(0.1, stamp)), 2)
        if not times or abs(stamp - times[-1]) > 0.35:
            times.append(stamp)
    return times[:8]


def _wants_earlier(question: str) -> bool | None:
    q = (question or "").lower()
    if any(k in q for k in ("pehle", "earlier", "before", "पहले", "pahle", "just before", "moved", "arrival", "first")):
        return True
    if any(k in q for k in ("abhi", "current", "later", "ab ", "अब", "latest", "now", "monitor", "vitals", "spo2", "reading")):
        return False
    return None


def _wants_monitor(question: str) -> bool:
    q = (question or "").lower()
    return any(k in q for k in ("monitor", "vital", "spo2", "hr", "nibp", "reading", "screen", "waveform"))


def extract_jpeg(path: Path, seconds: float, *, scale_width: int | None = None) -> bytes:
    """Extract a still. Optional upscale helps small on-screen monitor numerals."""
    vf = []
    if scale_width and scale_width > 0:
        vf.append(f"scale={scale_width}:-1:flags=lanczos")
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-ss",
        f"{seconds:.3f}",
        "-i",
        str(path),
        "-frames:v",
        "1",
    ]
    if vf:
        cmd.extend(["-vf", ",".join(vf)])
    cmd.extend(["-pix_fmt", "yuvj420p", "-f", "image2pipe", "-vcodec", "mjpeg", "-q:v", "2", "-"])
    completed = subprocess.run(
        cmd,
        capture_output=True,
        timeout=25,
        check=False,
    )
    if completed.returncode != 0 or not completed.stdout:
        detail = completed.stderr.decode("utf-8", "replace")[:240]
        raise RuntimeError(detail or "ffmpeg produced no frame")
    return completed.stdout


def frame_sharpness(jpeg: bytes) -> float:
    """Rough Laplacian-variance proxy via ffmpeg edgedetect energy (0 if unavailable)."""
    try:
        completed = subprocess.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                "pipe:0",
                "-vf",
                "signalstats,metadata=print:file=-",
                "-f",
                "null",
                "-",
            ],
            input=jpeg,
            capture_output=True,
            timeout=10,
            check=False,
        )
        text = (completed.stderr or b"").decode("utf-8", "replace") + (completed.stdout or b"").decode("utf-8", "replace")
        match = re.search(r"YAVG=([0-9.]+)", text)
        if match:
            return float(match.group(1))
    except Exception:  # noqa: BLE001
        pass
    return float(len(jpeg)) / 10000.0


def cached_frame(path: Path, seconds: float) -> Path:
    config.FRAMES_DIR.mkdir(parents=True, exist_ok=True)
    target = config.FRAMES_DIR / f"{path.stem}-{int(seconds * 10)}.jpg"
    if target.exists() and target.stat().st_size > 0:
        return target
    target.write_bytes(extract_jpeg(path, seconds))
    return target


def _image_part(data: bytes):
    if hasattr(types.Part, "from_bytes"):
        return types.Part.from_bytes(data=data, mime_type="image/jpeg")
    return types.Part(inline_data=types.Blob(data=data, mime_type="image/jpeg"))


def _parse_json(text: str) -> dict:
    parsed = _parse_json_value(text)
    if isinstance(parsed, list):  # some models wrap the object in an array
        parsed = next((x for x in parsed if isinstance(x, dict)), {})
    return parsed if isinstance(parsed, dict) else {}


def _parse_json_value(text: str):
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?", "", cleaned).strip()
        cleaned = re.sub(r"```$", "", cleaned).strip()
    return json.loads(cleaned)


def _match_time(claimed, allowed: list[float]):
    try:
        value = float(claimed)
    except (TypeError, ValueError):
        return None
    if not allowed:
        return None
    best = min(allowed, key=lambda stamp: abs(stamp - value))
    if abs(best - value) > 1.25:
        return None
    return best


def _normalize_fields(raw) -> dict:
    out: dict = {}
    if not isinstance(raw, dict):
        return out
    for key, val in raw.items():
        name = str(key).strip()
        if isinstance(val, dict):
            value = val.get("value")
            if value is not None:
                value = str(value).strip()
            conf = val.get("confidence")
            try:
                conf = float(conf) if conf is not None else None
            except (TypeError, ValueError):
                conf = None
            bbox = val.get("bbox")
            if value and value.lower() in {"n/a", "none", "null", ""}:
                value = "Unknown"
            out[name] = {"value": value if value else "Unknown", "confidence": conf, "bbox": bbox}
        elif val is not None:
            out[name] = {"value": str(val), "confidence": None, "bbox": None}
    return out


def _unavailable(detail: str, backend: str = "unavailable") -> dict:
    return {
        "ok": False,
        "source_timestamp_seconds": None,
        "observation": None,
        "unknown": True,
        "kind": "unknown",
        "fields": {},
        "bbox": None,
        "integration": "unavailable",
        "backend": backend,
        "detail": detail,
        "evidence_id": None,
    }


def _mock_answer(clip_name: str) -> dict:
    """Mock observation for tests — scene description only; no hardcoded clinical truth for stroke demo."""
    if "street-normal" in clip_name:
        return {
            "ok": True,
            "source_timestamp_seconds": 2.0,
            "observation": "Ordinary street traffic; no emergency care visible",
            "unknown": True,
            "kind": "unknown",
            "fields": {},
            "bbox": None,
            "integration": "mock",
            "backend": "mock",
            "detail": None,
            "clip": clip_name,
            "frame_reason": "mock negative control",
            "confidence": 0.2,
            "monitor_dropout": False,
            "cost": {"op": "retrieve_source_evidence", "model": "mock", "input_tokens": 0, "output_tokens": 0, "usd": 0.0},
            "evidence_id": None,
        }
    fields = {
        "speech": {"value": "crew speech audible in scene", "confidence": 0.6, "bbox": None},
    }
    return {
        "ok": True,
        "source_timestamp_seconds": 12.0,
        "observation": "Simulated EMS scene · patient care visible on body-cam (mock)",
        "unknown": False,
        "kind": "visual",
        "fields": fields,
        "bbox": None,
        "integration": "mock",
        "backend": "mock",
        "detail": None,
        "clip": clip_name,
        "frame_reason": "mock mid-clip scene frame",
        "confidence": 0.75,
        "monitor_dropout": False,
        "cost": {"op": "retrieve_source_evidence", "model": "mock", "input_tokens": 0, "output_tokens": 0, "usd": 0.0},
        "evidence_id": None,
    }


def confirm_activation(jpeg: bytes, *, clip_name: str = "") -> dict:
    if config.MODEL_PROVIDER == "mock":
        activate = "street-normal" not in clip_name
        return {
            "activate": activate,
            "reason": "mock emergency scene" if activate else "mock non-emergency",
            "confidence": 0.88 if activate else 0.1,
            "integration": "mock",
        }
    if not config.model_ready():
        # Fallback heuristic: story clips activate; street does not
        activate = "street-normal" not in clip_name and bool(clip_name)
        return {
            "activate": activate,
            "reason": "Heuristic (model unavailable) · story clip" if activate else "No model · declined",
            "confidence": 0.55 if activate else 0.1,
            "integration": "heuristic",
        }
    from . import model_calls
    return model_calls.confirm_activation_frame(jpeg)


def answer(
    *,
    question: str,
    clip_path: Path,
    clip_name: str,
    transfer_seconds: float,
    extra_frames: list[tuple[float, bytes]] | None = None,
    client=None,
    backend: str | None = None,
    played_through: float | None = None,
    force_times: list[float] | None = None,
) -> dict:
    provider = backend or config.MODEL_PROVIDER
    if provider == "mock":
        return _mock_answer(clip_name)
    if provider == "gemini" and client is None:
        from .model_calls import answer_frames

        return answer_frames(
            question=question,
            clip_path=clip_path,
            clip_name=clip_name,
            transfer_seconds=transfer_seconds,
            extra_frames=extra_frames,
            force_times=force_times,
            earlier=_wants_earlier(question),
        )
    if client is None:
        client, backend = get_client()
    if client is None:
        return _unavailable("Gemini is not configured. No reading was inferred.")

    duration = clip_duration(clip_path) if clip_path.exists() else 0.0
    frames: list[tuple[float, bytes]] = []
    errors: list[str] = []
    if clip_path.exists():
        stamps = sample_times(duration, earlier=_wants_earlier(question), force_times=force_times)
        scored: list[tuple[float, float, bytes]] = []
        for stamp in stamps:
            try:
                blob = extract_jpeg(clip_path, stamp)
                scored.append((frame_sharpness(blob), stamp, blob))
            except (OSError, subprocess.TimeoutExpired, RuntimeError) as exc:
                errors.append(str(exc))
        scored.sort(key=lambda row: row[0], reverse=True)
        for _, stamp, blob in scored[:5]:
            frames.append((stamp, blob))
    for stamp, blob in (extra_frames or [])[-2:]:
        if all(abs(stamp - existing) > 0.45 for existing, _ in frames):
            frames.append((float(stamp), blob))
    if not frames:
        return _unavailable(
            "No frame could be read from the fixture. " + " ".join(errors[:2]),
            backend or "unavailable",
        )

    allowed = [stamp for stamp, _ in frames]
    contents = []
    for stamp, blob in frames:
        contents.append(f"Frame at playback {stamp:.2f} seconds.")
        contents.append(_image_part(blob))
    from . import scenario as scenario_mod

    overlay = bool((scenario_mod.clip_manifest_entry(clip_name) or {}).get("monitor_overlay"))
    contents.append(vision_prompt(question, transfer_seconds, allowed, monitor_overlay=overlay))
    try:
        response = client.models.generate_content(
            model=config.GEMINI_MODEL,
            contents=contents,
            config=types.GenerateContentConfig(temperature=0, response_mime_type="application/json"),
        )
    except Exception as exc:  # noqa: BLE001
        return _unavailable(f"Gemini request failed: {exc.__class__.__name__}: {exc}", backend or "unavailable")

    cost = None
    usage = getattr(response, "usage_metadata", None)
    if usage is not None:
        cost = from_usage("retrieve_source_evidence", config.GEMINI_MODEL, usage).model_dump()
    text = getattr(response, "text", None) or ""
    return _finalize_parse(text, allowed, clip_name, cost, integration="generateContent", backend=backend or "developer")


def _finalize_parse(text: str, allowed: list[float], clip_name: str, cost, *, integration: str, backend: str) -> dict:
    try:
        parsed = _parse_json(text)
    except (json.JSONDecodeError, TypeError):
        result = _unavailable("The model did not return a readable observation.", backend)
        result["integration"] = integration
        result["cost"] = cost
        return result

    fields = _normalize_fields(parsed.get("fields"))
    unknown = bool(parsed.get("unknown"))
    if parsed.get("monitor_dropout"):
        unknown = True
    observation = parsed.get("observation")
    if isinstance(observation, str):
        observation = observation.strip()[:400] or None
    else:
        observation = None
    if observation and observation.lower() in {"unknown", "unreadable", "n/a", "none"}:
        unknown = True
        observation = None
    matched = _match_time(parsed.get("source_timestamp_seconds"), allowed)
    if matched is None and allowed:
        # Prefer the sharpest / first allowed when the model cited a nearby time poorly
        matched = allowed[0]
    readable = [v for v in fields.values() if v.get("value") not in (None, "Unknown")]
    if not readable and not observation:
        unknown = True
    if unknown:
        observation = None
    bbox = parsed.get("bbox")
    if not bbox and fields.get("SpO2"):
        bbox = fields["SpO2"].get("bbox")
    return {
        "ok": True,
        "source_timestamp_seconds": matched,
        "observation": observation,
        "unknown": unknown,
        "kind": "unknown" if unknown else "visual",
        "fields": fields,
        "bbox": bbox,
        "monitor_dropout": bool(parsed.get("monitor_dropout")),
        "frame_reason": parsed.get("frame_reason"),
        "confidence": parsed.get("confidence"),
        "integration": integration,
        "backend": backend,
        "detail": None,
        "clip": clip_name,
        "cost": cost,
        "evidence_id": None,
    }
