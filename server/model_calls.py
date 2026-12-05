"""Gemini calls that read frames, with retries while rate limited."""

from __future__ import annotations

import base64
import hashlib
import json
import time
import subprocess
from pathlib import Path

from . import config
from .cost import from_usage
from .instructions import activation_prompt, vision_prompt
from .vision import clip_duration, extract_jpeg, frame_sharpness, sample_times, _finalize_parse


def complete(messages: list[dict], **kwargs) -> dict:
    """Identical requests (the recorded case's scripted steps) are answered from disk."""
    kwargs.pop("tools", None)
    key = hashlib.sha1(json.dumps([kwargs.get("model") or config.VISION_MODEL, messages], sort_keys=True).encode()).hexdigest()
    disk = config.CACHE_DIR / "calls" / f"{key}.json"
    if disk.exists():
        return {**json.loads(disk.read_text(encoding="utf-8")), "usage": {}}
    result = _call(messages, **kwargs)
    if ((result.get("choices") or [{}])[0].get("message") or {}).get("content"):
        disk.parent.mkdir(parents=True, exist_ok=True)
        disk.write_text(json.dumps(result), encoding="utf-8")
    return result


def _call(messages: list[dict], **kwargs) -> dict:
    """One request, retried while the model is rate limiting."""
    from . import gemini

    for wait in (2, 5, 10):
        try:
            return gemini.complete(messages, **kwargs)
        except Exception as exc:  # noqa: BLE001
            if "429" not in str(exc):
                raise RuntimeError(f"Gemini: {exc}"[:400]) from exc
            time.sleep(wait)
    return gemini.complete(messages, **kwargs)


def _cost(payload: dict) -> dict | None:
    usage = payload.get("usage") or {}
    if not usage:
        return None

    class _U:
        prompt_tokens = int(usage.get("prompt_tokens") or 0)
        completion_tokens = int(usage.get("completion_tokens") or 0)

    return from_usage("retrieve_source_evidence", config.VISION_MODEL, _U(), path=config.MODEL_PROVIDER)


def _unavailable(detail: str) -> dict:
    return {
        "ok": False,
        "source_timestamp_seconds": None,
        "observation": None,
        "unknown": True,
        "kind": "unknown",
        "fields": {},
        "bbox": None,
        "integration": "unavailable",
        "backend": "gemini",
        "detail": detail,
        "evidence_id": None,
        "cost": None,
    }


def answer_frames(
    *,
    question: str,
    clip_path: Path,
    clip_name: str,
    transfer_seconds: float,
    extra_frames: list[tuple[float, bytes]] | None = None,
    force_times: list[float] | None = None,
    earlier: bool | None = None,
) -> dict:
    if not config.model_ready():
        return _unavailable("Gemini is not configured. No reading was inferred.")
    frames: list[tuple[float, bytes]] = []
    errors: list[str] = []
    duration = clip_duration(clip_path) if clip_path.exists() else 0.0
    from . import scenario as scenario_mod
    from .vision import _wants_monitor

    entry = scenario_mod.clip_manifest_entry(clip_name) or {}
    overlay = bool(entry.get("monitor_overlay"))
    monitor_window = entry.get("monitor_window")
    prefer_monitor = _wants_monitor(question) or overlay

    if clip_path.exists():
        scored: list[tuple[float, float, bytes]] = []
        stamps = sample_times(
            duration,
            earlier=earlier,
            force_times=force_times,
            monitor_window=monitor_window,
            prefer_monitor=prefer_monitor and (earlier is not True or bool(monitor_window)),
        )
        for stamp in stamps:
            try:
                # Upscale when hunting monitor numerals
                blob = extract_jpeg(clip_path, stamp, scale_width=1280 if prefer_monitor else None)
                scored.append((frame_sharpness(blob), stamp, blob))
            except (OSError, subprocess.TimeoutExpired, RuntimeError) as exc:
                errors.append(str(exc))
        scored.sort(key=lambda row: row[0], reverse=True)
        for _, stamp, blob in scored[:4]:
            frames.append((stamp, blob))
    for stamp, blob in (extra_frames or [])[-2:]:
        if all(abs(stamp - existing) > 0.45 for existing, _ in frames):
            frames.append((float(stamp), blob))
    if not frames:
        return _unavailable("No frame could be read from the fixture. " + " ".join(errors[:2]))

    allowed = [stamp for stamp, _ in frames]
    content: list[dict] = []
    for stamp, blob in frames:
        content.append({"type": "text", "text": f"Frame at playback {stamp:.2f} seconds."})
        encoded = base64.b64encode(blob).decode("ascii")
        content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{encoded}"}})
    content.append({"type": "text", "text": vision_prompt(question, transfer_seconds, allowed, monitor_overlay=overlay)})
    try:
        payload = complete([{"role": "user", "content": content}])
    except Exception as exc:  # noqa: BLE001
        return _unavailable(str(exc)[:500])

    text = ""
    choices = payload.get("choices") or []
    if choices:
        text = ((choices[0].get("message") or {}).get("content") or "") or ""
    result = _finalize_parse(text, allowed, clip_name, _cost(payload), integration=config.MODEL_PROVIDER, backend=config.MODEL_PROVIDER)
    if result.get("frame_reason") is None and frames:
        result["frame_reason"] = f"sharpest of {len(frames)} sampled frames @ {allowed[0]}s"
    return result


def confirm_activation_frame(jpeg: bytes) -> dict:
    if not config.model_ready():
        return {"activate": False, "reason": "Gemini unavailable", "confidence": 0.0, "integration": "unavailable"}
    encoded = base64.b64encode(jpeg).decode("ascii")
    content = [
        {"type": "text", "text": activation_prompt()},
        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{encoded}"}},
    ]
    try:
        payload = complete([{"role": "user", "content": content}], temperature=0)
    except Exception as exc:  # noqa: BLE001
        return {"activate": False, "reason": str(exc)[:500], "confidence": 0.0, "integration": config.MODEL_PROVIDER}
    text = ""
    choices = payload.get("choices") or []
    if choices:
        text = ((choices[0].get("message") or {}).get("content") or "") or ""
    try:
        from .vision import _parse_json
        parsed = _parse_json(text)
    except Exception:  # noqa: BLE001
        return {"activate": False, "reason": "Unparseable activation response", "confidence": 0.0, "integration": config.MODEL_PROVIDER}
    emergency = bool(parsed.get("emergency"))
    conf = float(parsed.get("confidence") or (0.8 if emergency else 0.2))
    return {
        "activate": emergency and conf >= 0.55,
        "reason": parsed.get("reason") or ("Emergency response detected" if emergency else "No emergency"),
        "confidence": conf,
        "integration": config.MODEL_PROVIDER,
        "cost": _cost(payload),
    }
