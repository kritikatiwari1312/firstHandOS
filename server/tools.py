"""Tools shared by the ADK agent and HTTP routes."""

from __future__ import annotations

import re

import json

import base64
import threading
from collections import deque
from pathlib import Path
from typing import Any, Optional

from . import config, scenario
from .errors import CaseError
from .store import get_store
from . import vision

_frames: deque[tuple[str, float, bytes]] = deque(maxlen=8)
_frames_lock = threading.Lock()
_CREW = {"id": "ravi", "name": "Alex Rivera", "role": "crew", "unit": "MED-7"}


def remember_frame(clip: str, timestamp_seconds: float, jpeg: bytes) -> None:
    with _frames_lock:
        _frames.append((clip, float(timestamp_seconds), jpeg))


def remember_frame_b64(clip: str, timestamp_seconds: float, image_base64: str) -> None:
    remember_frame(clip, timestamp_seconds, base64.b64decode(image_base64))


def recent_for(clip: str) -> list[tuple[float, bytes]]:
    with _frames_lock:
        return [(stamp, blob) for name, stamp, blob in _frames if name == clip]


def _failure(exc: CaseError) -> dict:
    return {"ok": False, **exc.body()}


def _persist_thumb(clip_name: str, stamp: float | None, jpeg: bytes | None = None) -> str | None:
    """Write a static JPEG under /media/frames so <img> tags work without auth headers."""
    if stamp is None and jpeg is None:
        return None
    config.FRAMES_DIR.mkdir(parents=True, exist_ok=True)
    path = scenario.clip_path(clip_name)
    try:
        if jpeg is None and path is not None and stamp is not None:
            jpeg = vision.extract_jpeg(path, float(stamp))
        if not jpeg:
            return None
        name = f"{Path(clip_name).stem}-{int(float(stamp or 0) * 10)}.jpg"
        target = config.FRAMES_DIR / name
        if not target.exists() or target.stat().st_size == 0:
            target.write_bytes(jpeg)
        return f"/media/frames/{name}"
    except Exception:  # noqa: BLE001
        if stamp is not None:
            return f"/api/frame?clip={clip_name}&t={stamp}"
        return None


def retrieve_source_evidence(question: str, played_through: float | None = None) -> dict:
    question = (question or "").strip()
    if len(question) < 3:
        return {"ok": False, "error": "question_required", "message": "Ask about the visible source."}
    store = get_store()
    state = store.get()
    clip_name = state["clip"]
    path = scenario.clip_path(clip_name)
    if path is None:
        return {"ok": False, "error": "missing_clip", "message": f"Clip {clip_name} is not on disk."}

    entry = scenario.clip_manifest_entry(clip_name)
    transfer = 5.0
    chapters = entry.get("chapters") or []
    if chapters:
        # Use second chapter mark as a soft timeline cue when present
        transfer = float(chapters[min(1, len(chapters) - 1)].get("t", transfer))
    result = vision.answer(
        question=question,
        clip_path=path,
        clip_name=clip_name,
        transfer_seconds=transfer,
        extra_frames=recent_for(clip_name),
        played_through=played_through,
    )
    cost = result.pop("cost", None)
    if cost:
        store.add_cost(cost if isinstance(cost, dict) else dict(cost))

    if result.get("ok") and result.get("integration") in {"generateContent", "gemini", "mock"}:
        stamp = result.get("source_timestamp_seconds")
        frame_url = _persist_thumb(clip_name, stamp)
        if frame_url is None and stamp is not None:
            frame_url = f"/api/frame?clip={clip_name}&t={stamp}"
        fields = result.get("fields") or {}
        overlay = bool(entry.get("monitor_overlay"))
        label = "Unreadable source" if result.get("unknown") else ("Monitor reading" if overlay else "Scene observation")
        if fields and not result.get("unknown"):
            readable = [k for k, v in fields.items() if v and v.get("value") not in (None, "Unknown")]
            if readable:
                label = ("Monitor · " if overlay else "Observed · ") + ", ".join(readable[:4])
        item = store.add_evidence({
            "kind": "unknown" if result.get("unknown") else "visual",
            "label": label,
            "value": None if result.get("unknown") else result.get("observation"),
            "observation": result.get("observation"),
            "unknown": bool(result.get("unknown")),
            "fields": fields,
            "bbox": result.get("bbox"),
            "source_timestamp_seconds": stamp,
            "source_clip": clip_name,
            "source_frame_url": frame_url,
            "notes": question[:400],
            "source": {"type": "frame", "clip": clip_name, "t": stamp, "why": result.get("frame_reason")},
        })
        store.set_panel("evidence", reason="Voice ask retrieved a source frame", focus={"evidence_id": item["id"]})
        store.log("agent", f"Source evidence proposed · {item.get('label')}")
        # Also land a snapshot card in the record
        if stamp is not None:
            store.add_snapshot({
                "reason": "crew_ask",
                "source_timestamp_seconds": stamp,
                "source_clip": clip_name,
                "thumbnail_url": frame_url,
                "fields": fields,
                "confidence": result.get("confidence"),
                "evidence_id": item["id"],
            })
        result["evidence_id"] = item["id"]
        result["evidence"] = item
    else:
        result["evidence_id"] = None
        result["ok"] = False
    return result


def confirm_emergency_scene(clip: str, timestamp_seconds: float, image_base64: str = "") -> dict:
    """Vision check: is an emergency response under way? Never activates street-normal."""
    path = scenario.clip_path(clip)
    jpeg = None
    if image_base64:
        try:
            jpeg = base64.b64decode(image_base64)
        except Exception:  # noqa: BLE001
            jpeg = None
    if jpeg is None and path and path.exists():
        try:
            jpeg = vision.extract_jpeg(path, float(timestamp_seconds or 2.0))
        except Exception as exc:  # noqa: BLE001
            return {"activate": False, "reason": f"Frame unavailable: {exc}", "confidence": 0.0}
    if jpeg is None:
        return {"activate": False, "reason": "No frame for activation check", "confidence": 0.0}
    # Recording waits on this check, so a positive result is kept per clip like the other footage analysis.
    disk = None
    if path and path.exists() and config.MODEL_PROVIDER != "mock":
        folder = config.CACHE_DIR / "activation"
        folder.mkdir(parents=True, exist_ok=True)
        disk = folder / f"{path.stem}-{path.stat().st_size}-{config.MODEL_PROVIDER}.json"
        if disk.exists():
            return {**json.loads(disk.read_text(encoding="utf-8")), "cost": None}
    result = vision.confirm_activation(jpeg, clip_name=clip)
    if disk and result.get("activate") and result.get("integration") == config.MODEL_PROVIDER:
        disk.write_text(json.dumps(result), encoding="utf-8")
    return result


def _cached_read(**kwargs) -> dict:
    """Vision read of a clip frame, cached on disk like transcription (only successful reads)."""
    import hashlib

    path = kwargs["clip_path"]
    key = f"{path.name}:{path.stat().st_size}:{kwargs['force_times']}:{kwargs['question']}:{config.VISION_MODEL}"
    folder = config.CACHE_DIR / "reads"
    folder.mkdir(parents=True, exist_ok=True)
    disk = folder / f"{hashlib.sha1(key.encode()).hexdigest()}.json"
    if disk.exists():
        return {**json.loads(disk.read_text(encoding="utf-8")), "cost": None}
    read = vision.answer(**kwargs)
    if any((f or {}).get("value") not in (None, "", "Unknown") for f in (read.get("fields") or {}).values()):
        disk.write_text(json.dumps({k: read.get(k) for k in ("fields", "observation", "monitor_dropout")}), encoding="utf-8")
    return read


def record_snapshot(body: dict[str, Any]) -> dict:
    store = get_store()
    clip = body.get("clip") or store.get().get("clip")
    stamp = body.get("timestamp_seconds")
    path = scenario.clip_path(clip)
    fields = body.get("fields")
    thumb = body.get("thumbnail_url")
    jpeg = None
    if body.get("image_base64"):
        try:
            jpeg = base64.b64decode(body["image_base64"])
        except Exception:  # noqa: BLE001
            jpeg = None
    reason = body.get("reason") or "periodic"
    why = body.get("why") or reason
    entry = scenario.clip_manifest_entry(clip) if clip else {}
    overlay = bool(entry.get("monitor_overlay"))
    if fields is None and path and stamp is not None and config.MODEL_PROVIDER != "mock":
        # Optional on-demand extract for auto snapshots — scene or monitor depending on manifest
        try:
            monitorish = overlay or "monitor" in str(reason).lower() or float(stamp or 0) >= float((entry.get("monitor_window") or {}).get("start") or 1e9)
            q = (
                "Extract all visible monitor fields (HR, SpO2, NIBP, RR, TEMP) from this frame. Never invent numbers."
                if monitorish
                else "Describe only what is clearly visible in this EMS scene frame. Do not invent vitals or monitor readings."
            )
            # Prefer a slightly later sharp frame inside the monitor window when stamp is at window start
            force = [float(stamp)]
            mw = entry.get("monitor_window") or {}
            if monitorish and mw.get("end") and stamp is not None:
                mid = (float(mw.get("start", stamp)) + float(mw["end"])) / 2
                if abs(float(stamp) - float(mw.get("start", 0))) < 1.5:
                    force = [round(mid, 2)] if stamp is None else [float(stamp)]
            read = _cached_read(
                question=q,
                clip_path=path,
                clip_name=clip,
                transfer_seconds=float((entry.get("chapters") or [{}])[min(1, max(0, len(entry.get("chapters") or []) - 1))].get("t", 5)),
                force_times=force,
            )
            fields = read.get("fields")
            if read.get("cost"):
                store.add_cost(read["cost"] if isinstance(read["cost"], dict) else dict(read["cost"]))
            # Never flag monitor dropout on footage / times with no monitor in view
            dropoutish = bool(read.get("monitor_dropout")) or (
                isinstance(read.get("observation"), str) and "NO SIGNAL" in read["observation"].upper()
            )
            if dropoutish and monitorish:
                store.log("capture", f"Monitor dropout at {stamp}s · {clip}")
                reason = "monitor_dropout"
                why = "NO SIGNAL / monitor dropout — not recorded as a reading"
                fields = fields or {}
            elif dropoutish and not monitorish:
                # Scene frame — ignore false dropout; keep scene observation only
                why = why or "Scene observation (no monitor yet)"
                # Strip invented vitals Unknown spam from non-monitor frames
                cleaned = {}
                for fk, fv in (fields or {}).items():
                    val = (fv or {}).get("value")
                    if fk.lower() in {"hr", "spo2", "nibp", "rr", "temp", "alarm"} and val in (None, "", "Unknown"):
                        continue
                    cleaned[fk] = fv
                fields = cleaned
            alarm = (fields or {}).get("alarm") or {}
            if alarm.get("value") not in (None, "", "Unknown") and reason in {"periodic", "monitor_first_seen", "monitor_later"}:
                reason = "alarm"
                why = f"Alarm banner: {alarm.get('value')}"
            # Vision "Unknown" must never overwrite a known value already on the sheet
            if fields:
                known = {}
                for s in store.get().get("snapshots") or []:
                    for fk, fv in (s.get("fields") or {}).items():
                        val = (fv or {}).get("value")
                        if val not in (None, "", "Unknown"):
                            known[fk] = val
                for ev in store.get().get("evidence") or []:
                    for fk, fv in (ev.get("fields") or {}).items():
                        val = (fv or {}).get("value")
                        if val not in (None, "", "Unknown"):
                            known[fk] = val
                pruned = {}
                for fk, fv in fields.items():
                    val = (fv or {}).get("value")
                    if val in (None, "", "Unknown") and fk in known:
                        continue  # keep prior known; do not land Unknown
                    pruned[fk] = fv
                fields = pruned
        except Exception:  # noqa: BLE001
            fields = fields or {}
    if not thumb:
        thumb = _persist_thumb(clip, stamp, jpeg)
    # Trend note for value-change snapshots
    if reason == "value_change" and fields:
        prev = None
        for s in reversed(store.get().get("snapshots") or []):
            pv = (s.get("fields") or {}).get("SpO2", {}).get("value")
            if pv and pv != "Unknown":
                prev = pv
                break
        cur = (fields.get("SpO2") or {}).get("value")
        if prev and cur and prev != cur:
            why = f"SpO2 {prev} → {cur}"
    snap = store.add_snapshot({
        "reason": reason,
        "source_timestamp_seconds": stamp,
        "source_clip": clip,
        "thumbnail_url": thumb,
        "fields": fields or {},
        "confidence": body.get("confidence"),
        "why": why,
    })
    return {"ok": True, "snapshot": snap}


def draft_handover(eta_minutes: int) -> dict:
    try:
        version = get_store().prepare(int(eta_minutes), actor=_CREW, via="agent")
    except CaseError as exc:
        return _failure(exc)
    get_store().set_panel("handover", reason="Draft prepared")
    return {"ok": True, "published": False, **version}


def approve_and_publish(version: int) -> dict:
    try:
        published = get_store().approve(int(version), actor=_CREW, phrase="Approved by the incident agent", via="agent")
    except CaseError as exc:
        return _failure(exc)
    return {"ok": True, "published": True, **published}


def query_hospital_status() -> dict:
    state = get_store().get()
    dest = state.get("destination")
    if not dest:
        return {"ok": True, "published": None, "message": "No destination chosen yet."}
    view = get_store().hospital_view(dest["facility_id"])
    view["ok"] = True
    published = view.get("published")
    bay = view.get("bay_task")
    ack = next((a for a in (view.get("alerts") or []) if a.get("status") == "acknowledged"), None)
    view["message"] = (
        f"Published ETA {published['eta_minutes']} min (v{published['version']}). "
        f"Ack: {'yes v'+str(ack['version']) if ack else 'pending'}. "
        f"Bay: {bay['status'] if bay else 'not assigned'}."
    ) if published else "No published handover yet."
    return view


def _is_hindi_script(text: str) -> bool:
    return any("\u0900" <= ch <= "\u097F" for ch in (text or ""))


def _stt_language_for(kind: str) -> str | None:
    """Goa Hindi witness must force language=hi (Devanagari). Crew speech stays English."""
    crash = getattr(config, "INCIDENT_INSTRUCTION_KEY", "") == "crash"
    if kind == "witness" and crash:
        return "hi"
    if crash and kind == "crew":
        return "en"
    return "en"


def _stt_prompt_for(kind: str, language: str | None) -> str:
    if language == "hi":
        return (
            "आपातकालीन दृश्य। गवाह हिंदी में बोल रहा है। "
            "केवल सुनी गई बात को देवनागरी में लिखें। अंग्रेज़ी में न लिखें।"
        )
    if getattr(config, "INCIDENT_INSTRUCTION_KEY", "") == "crash":
        return "Emergency medical scene. Transcribe exactly what is said in English."
    return "Emergency medical scene speech in English. Transcribe exactly what is said."


def _llm_translate_hi_en(text: str) -> str | None:
    """Translate Hindi (or Hinglish) witness/crew lines via the text LLM. Real output only."""
    if not text or not text.strip():
        return None
    if config.MODEL_PROVIDER == "mock" or not config.model_ready():
        return None
    from . import model_calls

    try:
        res = model_calls.complete(
            [
                {
                    "role": "system",
                    "content": (
                        "Translate the EMS/scene speech into clear concise English. "
                        'Return JSON {"en": "..."}. Preserve meaning; do not invent clinical facts. '
                        "If the text is already English, return it cleaned under en."
                    ),
                },
                {"role": "user", "content": text},
            ],
            model=config.TEXT_MODEL,
        )
        raw = (
            res.get("content")
            or res.get("text")
            or (((res.get("choices") or [{}])[0].get("message") or {}).get("content"))
            or ""
        )
        if isinstance(raw, list):
            raw = " ".join(str(p.get("text") or p) for p in raw)
        found = re.search(r"\{.*\}", str(raw), re.S)
        if found:
            data = json.loads(found.group(0))
            en = (data.get("en") or data.get("translation") or "").strip()
            if en:
                return en[:400]
        # Fallback: plain text reply
        cleaned = str(raw).strip().strip('"')
        if cleaned and not cleaned.startswith("{"):
            return cleaned[:400]
    except Exception as exc:  # noqa: BLE001
        get_store().log("capture", f"Translation failed: {exc.__class__.__name__}")
    return None


def _extract_clip_audio(clip_path: Path, start: float, end: float) -> Path | None:
    """Stable 16 kHz wav for a footage window (STT cache + ♪ playback)."""
    from .providers import stt as stt_provider

    if not clip_path or not Path(clip_path).exists():
        return None
    return stt_provider.ensure_window_wav(Path(clip_path), float(start), float(end))


def transcribe_footage_window(
    *,
    clip: str | None = None,
    start_seconds: float = 5.0,
    end_seconds: float = 20.0,
    noisy: bool = False,
    kind: str = "crew",
) -> dict:
    """Transcribe bodycam audio into the record. Never invent a bystander if none is heard."""
    from .providers import stt as stt_provider

    store = get_store()
    state = store.get()
    clip_name = clip or state.get("clip") or "main.mp4"
    entry = scenario.clip_manifest_entry(clip_name)
    # Honor manifest: null witness_window means no bystander invent path
    if kind == "witness" and entry.get("witness_window") is None and "witness_window" in entry:
        store.log("capture", f"No bystander window in manifest for {clip_name} — not inventing")
        store.set_facts([
            {
                "id": "fact-onset",
                "label": "Onset time",
                "display": None,
                "status": "unknown",
                "basis": "absent",
                "basis_note": "No bystander statement in this clip",
            },
        ], {"source": "manifest", "synthetic": False})
        return {
            "ok": True,
            "evidence": None,
            "transcript": "",
            "translation": None,
            "skipped": True,
            "reason": "no_witness_window",
            "caption": None,
        }

    path = scenario.clip_path(clip_name)
    language = _stt_language_for(kind)
    prompt = _stt_prompt_for(kind, language)
    transcript = ""
    translation = None
    provider = None
    unclear = None
    conf = None
    cached = False
    seconds = None
    result: dict = {}

    if path is not None:
        try:
            result = stt_provider.transcribe_window(
                path,
                float(start_seconds),
                float(end_seconds),
                prompt=prompt,
                language=language,
            )
            transcript = (result.get("text") or "").strip()
            provider = result.get("provider")
            conf = stt_provider.confidence(result)
            unclear = stt_provider.is_unclear(result)
            cached = bool(result.get("cached"))
            seconds = result.get("seconds")
            # Hindi / Devanagari → LLM English translation
            if transcript and (language == "hi" or _is_hindi_script(transcript)):
                translation = _llm_translate_hi_en(transcript)
        except Exception as exc:  # noqa: BLE001
            store.log("capture", f"STT failed: {exc.__class__.__name__}: {exc}"[:160])

    speaker = "Crew" if kind != "witness" else "Bystander"
    caption_lang = "hi" if (language == "hi" or _is_hindi_script(transcript)) else "en"
    if not transcript:
        observation = (
            "No intelligible speech in this audio window"
            + (" (siren / noise stress)" if noisy else "")
            + ". Onset time remains Unknown."
        )
        if unclear:
            observation = f"Low-confidence audio ({unclear}). Ask to repeat. Onset time remains Unknown."
        # Do not invent a bystander card when nothing was heard
        if kind == "witness":
            store.set_facts([
                {
                    "id": "fact-onset",
                    "label": "Onset time",
                    "display": None,
                    "status": "unknown",
                    "basis": "absent",
                    "basis_note": "Nothing intelligible in audio",
                },
            ], {"source": "footage_audio", "synthetic": False, "provider": provider})
            store.log("capture", f"Audio empty · {clip_name} {start_seconds}-{end_seconds}s · no bystander invented")
            return {
                "ok": True,
                "evidence": None,
                "transcript": "",
                "translation": None,
                "unclear": unclear,
                "provider": provider,
                "confidence": conf,
                "cached": cached,
                "seconds": seconds,
                "caption": None,
                "skipped": True,
            }
    else:
        observation = f"{speaker} (footage {start_seconds:.0f}–{end_seconds:.0f}s): {transcript}"
        if translation:
            observation += f" · {translation}"
        observation += ". Onset time: Unknown unless stated."

    store.caption(speaker, transcript or "(unintelligible)", en=translation, kind="heard", language=caption_lang)
    fields = {}
    if kind != "witness":
        audio = None
        if config.MODEL_PROVIDER == "gemini" and path is not None:
            audio = _extract_clip_audio(path, float(start_seconds), float(end_seconds))
        fields = _speech_fields(transcript, audio)
    item = store.add_evidence({
        "fields": fields,
        "kind": "witness" if kind == "witness" else "audio",
        "label": "Crew speech (footage audio)" if kind != "witness" else "Bystander (footage audio)",
        "value": transcript or "Unintelligible",
        "observation": observation,
        "unknown": not bool(transcript),
        "transcript": transcript or None,
        "translation": translation,
        "en": translation,
        "language": caption_lang,
        "source_timestamp_seconds": float(start_seconds),
        "source_clip": clip_name,
        "source": {
            "type": "footage_audio",
            "clip": clip_name,
            "start": float(start_seconds),
            "end": float(end_seconds),
            "provider": provider,
            "noisy": noisy,
            "confidence": conf,
            "cached": cached,
            "seconds": seconds,
            "language": language,
        },
        "notes": "Transcribed from bodycam audio during playback",
    })
    store.set_facts([
        {
            "id": "fact-onset",
            "label": "Onset time",
            "display": None,
            "status": "unknown",
            "basis": "absent",
            "basis_note": "Unseen/unheard = Unknown",
            "quote": transcript or None,
            "speaker": speaker,
            "start": float(start_seconds),
            "end": float(end_seconds),
        },
    ], {"source": "footage_audio", "synthetic": False, "provider": provider})
    store.set_panel("memory", reason="Footage audio transcribed")
    store.log(
        "capture",
        f"Audio transcription · {clip_name} {start_seconds}-{end_seconds}s · "
        f"{provider or 'none'} · cached={cached} · {seconds}s",
    )
    return {
        "ok": True,
        "evidence": item,
        "transcript": transcript,
        "translation": translation,
        "unclear": unclear,
        "provider": provider,
        "confidence": conf,
        "cached": cached,
        "seconds": seconds,
        "language": language,
        "caption": transcript,
    }


_SPEECH_FIELD_CACHE: dict[str, dict] = {}
_SPEECH_FIELD_LOCK = threading.Lock()


def _speech_fields(transcript: str, audio: Path | None = None) -> dict:
    """Sort heard speech into handover lines. Cached by transcript hash. Real LLM only."""
    if not transcript:
        return {}
    import hashlib

    key = hashlib.sha1(f"{config.TEXT_MODEL}:{bool(audio)}:{transcript.strip()}".encode()).hexdigest()
    with _SPEECH_FIELD_LOCK:
        if key in _SPEECH_FIELD_CACHE:
            return dict(_SPEECH_FIELD_CACHE[key])
    # Disk cache
    cache_dir = config.CACHE_DIR / "speech_fields"
    cache_dir.mkdir(parents=True, exist_ok=True)
    disk = cache_dir / f"{key}.json"
    if disk.exists():
        try:
            data = json.loads(disk.read_text(encoding="utf-8"))
            with _SPEECH_FIELD_LOCK:
                _SPEECH_FIELD_CACHE[key] = data
            return dict(data)
        except (OSError, json.JSONDecodeError):
            pass

    if config.MODEL_PROVIDER == "mock" or not config.model_ready():
        return {}

    from . import model_calls

    try:
        res = model_calls.complete(
            [
                {
                    "role": "system",
                    "content": (
                        "From the EMS crew speech, return only a JSON object with any of these keys that are explicitly said: "
                        "chief (patient complaint), FAST (stroke screens or glucose results), care (treatments or actions done or planned). "
                        "Each value is a short phrase under 90 characters that keeps every number said, such as the glucose value. Omit keys not said. Never infer."
                    ),
                },
                {"role": "user", "content": transcript if not audio else [
                    {"type": "image_url", "image_url": {"url": "data:audio/wav;base64," + base64.b64encode(Path(audio).read_bytes()).decode()}},
                    {"type": "text", "text": "Listen to the audio; the rough transcript may have mistakes: " + transcript},
                ]},
            ],
            model=config.TEXT_MODEL,
        )
        text = (
            res.get("content")
            or res.get("text")
            or (((res.get("choices") or [{}])[0].get("message") or {}).get("content"))
            or ((res.get("message") or {}).get("content"))
            or ""
        )
        if isinstance(text, list):
            text = " ".join(str(p.get("text") or p) for p in text)
        found = re.search(r"\{.*\}", str(text), re.S)
        data = json.loads(found.group(0)) if found else {}
        fields = {k: {"value": str(v)[:120]} for k, v in data.items() if k in {"chief", "FAST", "care"} and v}
        with _SPEECH_FIELD_LOCK:
            _SPEECH_FIELD_CACHE[key] = fields
        try:
            disk.write_text(json.dumps(fields), encoding="utf-8")
        except OSError:
            pass
        return fields
    except Exception as exc:  # noqa: BLE001
        get_store().log("capture", f"Speech sorting failed: {exc.__class__.__name__}")
        return {}


def attach_witness_report() -> dict:
    """Voice ask for bystander — only if manifest allows a window; never invent."""
    store = get_store()
    clip = store.get().get("clip") or "main.mp4"
    entry = scenario.clip_manifest_entry(clip)
    window = entry.get("witness_window")
    if window is None:
        return transcribe_footage_window(clip=clip, kind="witness", noisy="noisy" in str(clip))
    return transcribe_footage_window(
        clip=clip,
        start_seconds=float(window.get("start", 5)),
        end_seconds=float(window.get("end", 20)),
        noisy="noisy" in str(clip),
        kind="witness",
    )


def _windows_for_entry(entry: dict) -> list[tuple[str, float, float]]:
    windows: list[tuple[str, float, float]] = []
    ww = entry.get("witness_window")
    if isinstance(ww, dict) and ww.get("end"):
        windows.append(("witness", float(ww.get("start", 0)), float(ww.get("end", 10))))
    crew_list = entry.get("crew_audio_windows")
    if not crew_list and entry.get("crew_audio_window"):
        crew_list = [entry["crew_audio_window"]]
    for cw in crew_list or []:
        windows.append(("crew", float(cw.get("start", 6)), float(cw.get("end", 18))))
    return windows


def prewarm_clip_transcription(clip: str | None = None) -> dict:
    """Run Whisper on manifest audio windows to fill the disk cache — does not write evidence."""
    from .providers import stt as stt_provider

    store = get_store()
    clip_name = clip or store.get().get("clip") or scenario.default_clip()
    entry = scenario.clip_manifest_entry(clip_name)
    path = scenario.clip_path(clip_name)
    results = []
    for kind, start, end in _windows_for_entry(entry):
        language = _stt_language_for(kind)
        prompt = _stt_prompt_for(kind, language)
        item = {"kind": kind, "start": start, "end": end, "ok": False, "language": language}
        if path is not None:
            try:
                result = stt_provider.transcribe_window(
                    path, start, end, prompt=prompt, language=language,
                )
                item.update({
                    "ok": True,
                    "transcript": (result.get("text") or "").strip()[:200],
                    "provider": result.get("provider"),
                    "cached": result.get("cached"),
                    "seconds": result.get("seconds"),
                })
            except Exception as exc:  # noqa: BLE001
                item["error"] = f"{exc.__class__.__name__}: {exc}"[:160]
        results.append(item)
    return {"ok": True, "clip": clip_name, "windows": results}


def prewarm_all_manifest_windows() -> dict:
    """At server start: warm Whisper, then pre-transcribe every incident's audio windows."""
    import time
    from . import incidents
    from .providers import stt as stt_provider

    started = time.monotonic()
    stt_provider.warm()
    report: list[dict] = []
    active = config.ACTIVE_INCIDENT_ID
    try:
        for inc in incidents.list_incidents():
            try:
                incidents.apply_incident(inc["id"])
            except Exception as exc:  # noqa: BLE001
                report.append({"incident": inc.get("id"), "ok": False, "error": str(exc)[:120]})
                continue
            manifest = scenario.footage_manifest() or {}
            clips = (manifest.get("clips") or {})
            # Prefer playlist primary + any with audio windows
            names = list(manifest.get("playlist") or [])
            for name, entry in clips.items():
                if name not in names and _windows_for_entry(entry if isinstance(entry, dict) else {}):
                    names.append(name)
            for name in names:
                entry = scenario.clip_manifest_entry(name)
                if not _windows_for_entry(entry):
                    continue
                if entry.get("negative"):
                    continue
                r = prewarm_clip_transcription(name)
                report.append({
                    "incident": inc["id"],
                    "clip": name,
                    "windows": r.get("windows") or [],
                })
    finally:
        try:
            incidents.apply_incident(active)
        except Exception:  # noqa: BLE001
            pass
    elapsed = round(time.monotonic() - started, 2)
    summary = {"ok": True, "seconds": elapsed, "clips": report}
    stt_provider.status["prewarm"] = summary
    return summary


def search_incident_memory(question: str) -> dict:
    """Search earlier scenes, statements, captions, and synthetic patient history."""
    store = get_store()
    state = store.get()
    q = (question or "").strip().lower()
    hits: list[dict] = []

    for cap in state.get("captions") or []:
        blob = f"{cap.get('speaker', '')} {cap.get('text', '')} {cap.get('en') or ''}".lower()
        if q and any(tok in blob for tok in q.split() if len(tok) > 2):
            hits.append({"kind": "caption", "text": cap.get("text"), "en": cap.get("en"), "speaker": cap.get("speaker")})

    for ev in state.get("evidence") or []:
        blob = f"{ev.get('label', '')} {ev.get('observation') or ''} {ev.get('transcript') or ''} {ev.get('translation') or ''}".lower()
        if q and any(tok in blob for tok in q.split() if len(tok) > 2):
            hits.append({
                "kind": "evidence",
                "id": ev.get("id"),
                "label": ev.get("label"),
                "text": ev.get("observation") or ev.get("transcript"),
                "t": ev.get("source_timestamp_seconds"),
                "frame_url": ev.get("source_frame_url"),
            })

    for fact in state.get("facts") or []:
        blob = f"{fact.get('label', '')} {fact.get('display') or ''} {fact.get('quote') or ''}".lower()
        if q and any(tok in blob for tok in q.split() if len(tok) > 2):
            hits.append({"kind": "fact", "label": fact.get("label"), "text": fact.get("display") or fact.get("quote"), "status": fact.get("status")})

    for anchor in scenario.CASE.get("timeline_anchors") or []:
        blob = f"{anchor.get('label', '')} {anchor.get('note') or ''} {anchor.get('clock') or ''}".lower()
        if q and any(tok in blob for tok in q.split() if len(tok) > 2):
            hits.append({"kind": "timeline", "label": anchor.get("label"), "clock": anchor.get("clock"), "text": anchor.get("note")})

    bundle = scenario.patient_bundle()
    entries = bundle.get("entry") or []
    history_bits = []
    for ent in entries[:20]:
        res = ent.get("resource") or {}
        rtype = res.get("resourceType")
        summary = res.get("code", {}).get("text") if isinstance(res.get("code"), dict) else None
        if not summary and isinstance(res.get("vaccineCode"), dict):
            summary = res.get("vaccineCode", {}).get("text")
        if isinstance(res.get("reaction"), list) and res["reaction"]:
            summary = summary or str(res["reaction"][0])[:80]
        blob = f"{rtype} {summary or ''} {json.dumps(res)[:200]}".lower()
        if q and any(tok in blob for tok in q.split() if len(tok) > 2):
            history_bits.append({"kind": "fhir", "type": rtype, "text": summary or rtype})

    store.set_panel("memory" if hits else "history", reason="Ask searched incident memory")
    if not hits and not history_bits:
        reply = (
            f"No earlier scene or statement matched. Synthetic FHIR bundle has {len(entries)} entries."
            if entries
            else "No earlier scenes, statements, or FHIR history matched that ask."
        )
    else:
        parts = []
        for h in (hits + history_bits)[:6]:
            parts.append(f"{h.get('kind')}: {h.get('text') or h.get('label')}")
        reply = "Found: " + " | ".join(parts)
    return {"ok": True, "hits": hits[:12], "history": history_bits[:8], "message": reply, "bundle_size": len(entries)}


ADK_TOOLS = [retrieve_source_evidence, draft_handover, approve_and_publish, query_hospital_status, attach_witness_report]


def responder_draft(eta_minutes: int, *, actor: dict, idempotency_key: Optional[str] = None, via: str = "manual") -> dict:
    version = get_store().prepare(int(eta_minutes), actor=actor, via=via, idempotency_key=idempotency_key)
    get_store().set_panel("handover", reason="Draft prepared")
    return {"ok": True, "published": False, **version}


def responder_approve(version: int, *, actor: dict, phrase: Optional[str] = None, idempotency_key: Optional[str] = None, via: str = "manual") -> dict:
    published = get_store().approve(int(version), actor=actor, phrase=phrase, via=via, idempotency_key=idempotency_key)
    return {"ok": True, "published": True, **published}
