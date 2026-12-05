"""Speech-to-text with segment and word timestamps.

Local faster-whisper large-v3-turbo on CPU/int8 with a fixed HuggingFace
download_root. Never attempts CUDA on this machine. Results are cached on disk
keyed by clip+window+model (or file identity) so crew windows can be
pre-transcribed at server start and reused during playback.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Optional


from .. import config

_model = None
_model_lock = threading.Lock()
_infer_lock = threading.Lock()  # serialise Whisper jobs — one at a time on CPU
status = {
    "provider": None,
    "model": None,
    "loaded": False,
    "error": None,
    "last_seconds": None,
    "last_cached": None,
    "prewarm": None,
}

# Tuned for CPU latency: beam 1 + VAD beats beam 5 for live sheet fill.
_BEAM_SIZE = int(os.getenv("WHISPER_BEAM_SIZE", "1") or "1")
_CPU_THREADS = int(os.getenv("WHISPER_CPU_THREADS", "0") or "0")  # 0 = let ctranslate2 decide
_VAD = (os.getenv("WHISPER_VAD", "1") or "1").lower() not in {"0", "false", "no"}


def _cache_dir() -> Path:
    d = config.CACHE_DIR / "transcripts"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _audio_window_dir() -> Path:
    d = config.CACHE_DIR / "audio_windows"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _model_tag() -> str:
    return f"{config.WHISPER_MODEL}:{config.WHISPER_DEVICE}:{config.WHISPER_COMPUTE}:b{_BEAM_SIZE}"


def _cache_key_file(path: Path, *, prompt: Optional[str] = None, language: Optional[str] = None) -> Path:
    h = hashlib.sha1()
    h.update(str(path.resolve()).encode())
    try:
        st = path.stat()
        h.update(f"{st.st_size}:{st.st_mtime_ns}".encode())
    except OSError:
        pass
    if prompt:
        h.update(prompt.encode())
    if language:
        h.update(f"lang:{language}".encode())
    h.update(_model_tag().encode())
    return _cache_dir() / f"{h.hexdigest()}.json"


def window_cache_key(
    clip_path: Path,
    start: float,
    end: float,
    *,
    prompt: Optional[str] = None,
    language: Optional[str] = None,
) -> Path:
    """Stable disk-cache key for a footage window (file + window + model + lang)."""
    h = hashlib.sha1()
    h.update(b"window-v2:")
    # Name and size only, so results saved on one machine are found on another.
    try:
        h.update(f"{clip_path.name}:{clip_path.stat().st_size}".encode())
    except OSError:
        h.update(clip_path.name.encode())
    h.update(f"{float(start):.3f}:{float(end):.3f}".encode())
    if prompt:
        h.update(prompt.encode())
    if language:
        h.update(f"lang:{language}".encode())
    h.update(_model_tag().encode())
    return _cache_dir() / f"{h.hexdigest()}.json"


def window_audio_path(clip_path: Path, start: float, end: float) -> Path:
    """Stable wav path for a footage window (shared by STT + ♪ playback)."""
    h = hashlib.sha1()
    h.update(b"wav-v1:")
    h.update(str(clip_path.resolve()).encode())
    try:
        st = clip_path.stat()
        h.update(f"{st.st_size}:{st.st_mtime_ns}".encode())
    except OSError:
        pass
    h.update(f"{float(start):.3f}:{float(end):.3f}".encode())
    return _audio_window_dir() / f"{h.hexdigest()}.wav"


def ensure_window_wav(clip_path: Path, start: float, end: float) -> Optional[Path]:
    """Extract (or reuse) a 16 kHz mono wav for [start, end] on clip_path."""
    if not clip_path or not Path(clip_path).exists():
        return None
    out = window_audio_path(Path(clip_path), start, end)
    if out.exists() and out.stat().st_size > 44:
        return out
    dur = max(0.5, float(end) - float(start))
    tmp = out.with_suffix(".tmp.wav")
    try:
        subprocess.run(
            [
                "ffmpeg", "-y", "-loglevel", "error",
                "-ss", str(float(start)), "-t", str(dur),
                "-i", str(clip_path),
                "-vn", "-ac", "1", "-ar", "16000", str(tmp),
            ],
            check=True,
            timeout=90,
        )
        tmp.replace(out)
        return out
    except Exception:  # noqa: BLE001
        tmp.unlink(missing_ok=True)
        return None


def _load_whisper():
    global _model
    with _model_lock:
        if _model is not None:
            return _model
        if "torch" not in sys.modules:
            sys.modules["torch"] = None  # ctranslate2 does not need torch
        from faster_whisper import WhisperModel

        # LAYOUT: always CPU + int8 + download_root. Never try CUDA.
        device = "cpu"
        compute = "int8"
        download_root = config.WHISPER_DOWNLOAD_ROOT or None
        try:
            kwargs = {"device": device, "compute_type": compute}
            if download_root:
                Path(download_root).mkdir(parents=True, exist_ok=True)
                kwargs["download_root"] = download_root
            if _CPU_THREADS > 0:
                kwargs["cpu_threads"] = _CPU_THREADS
            _model = WhisperModel(config.WHISPER_MODEL, **kwargs)
        except Exception as exc:  # noqa: BLE001
            status["error"] = f"{exc.__class__.__name__}: {exc}"[:200]
            raise
        status.update({
            "provider": "local-whisper",
            "model": f"faster-whisper {config.WHISPER_MODEL} ({device}/{compute} beam={_BEAM_SIZE})",
            "loaded": True,
            "error": None,
        })
        return _model


def warm() -> None:
    try:
        _load_whisper()
    except Exception as exc:  # noqa: BLE001
        status["error"] = f"{exc.__class__.__name__}: {exc}"[:200]


def to_wav16k(src: Path) -> Path:
    config.CACHE_DIR.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(suffix=".wav", dir=str(config.CACHE_DIR))
    os.close(fd)
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-ac", "1", "-ar", "16000", name],
        check=True,
        timeout=60,
    )
    return Path(name)


def _read_cache(cache_path: Path) -> Optional[dict]:
    if not cache_path.exists():
        return None
    try:
        cached = json.loads(cache_path.read_text(encoding="utf-8"))
        cached["cached"] = True
        status["last_seconds"] = cached.get("seconds")
        status["last_cached"] = True
        return cached
    except (OSError, json.JSONDecodeError):
        return None


def _write_cache(cache_path: Path, out: dict) -> None:
    try:
        cache_path.write_text(json.dumps(out), encoding="utf-8")
    except OSError:
        pass


def _run_local(wav: Path, *, word_timestamps: bool, prompt: Optional[str], language: Optional[str]) -> dict:
    model = _load_whisper()
    started = time.monotonic()
    kwargs = {
        "beam_size": max(1, _BEAM_SIZE),
        "word_timestamps": word_timestamps,
        "vad_filter": _VAD,
        "initial_prompt": prompt,
        "condition_on_previous_text": False,
    }
    if language:
        kwargs["language"] = language
    # Serialise CPU inference so concurrent windows don't thrash
    with _infer_lock:
        segments, info = model.transcribe(str(wav), **kwargs)
        segs = []
        for i, s in enumerate(segments):
            words = [
                {"w": w.word, "start": round(w.start, 2), "end": round(w.end, 2), "p": round(w.probability, 3)}
                for w in (s.words or [])
            ]
            segs.append({
                "id": i,
                "start": round(s.start, 2),
                "end": round(s.end, 2),
                "text": s.text.strip(),
                "avg_logprob": round(s.avg_logprob, 3),
                "no_speech_prob": round(s.no_speech_prob, 3),
                "words": words,
            })
    out = {
        "text": " ".join(s["text"] for s in segs).strip(),
        "language": getattr(info, "language", language),
        "language_probability": round(getattr(info, "language_probability", 0) or 0, 3),
        "segments": segs,
        "duration": round(getattr(info, "duration", 0) or 0, 2),
        "provider": "local-whisper",
        "model": status.get("model") or config.WHISPER_MODEL,
        "seconds": round(time.monotonic() - started, 2),
        "cached": False,
        "beam_size": max(1, _BEAM_SIZE),
        "vad_filter": _VAD,
    }
    status["last_seconds"] = out["seconds"]
    status["last_cached"] = False
    return out


def transcribe(
    path: Path,
    *,
    word_timestamps: bool = True,
    prompt: Optional[str] = None,
    language: Optional[str] = None,
) -> dict:
    """Transcribe an audio file. Prefer transcribe_window for footage slices."""
    config.CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_path = _cache_key_file(path, prompt=prompt, language=language)
    hit = _read_cache(cache_path)
    if hit:
        return hit

    # If path is already a 16k wav under our cache, skip re-encode
    wav = path
    unlink_wav = False
    if path.suffix.lower() != ".wav" or "audio_windows" not in str(path):
        wav = to_wav16k(path)
        unlink_wav = True
    try:
        out = _run_local(wav, word_timestamps=word_timestamps, prompt=prompt, language=language)
        _write_cache(cache_path, out)
        return out
    finally:
        if unlink_wav:
            wav.unlink(missing_ok=True)


def transcribe_window(
    clip_path: Path,
    start: float,
    end: float,
    *,
    word_timestamps: bool = True,
    prompt: Optional[str] = None,
    language: Optional[str] = None,
) -> dict:
    """Transcribe a footage window. Cache keyed by file+window+model+language."""
    config.CACHE_DIR.mkdir(parents=True, exist_ok=True)
    clip_path = Path(clip_path)
    cache_path = window_cache_key(clip_path, start, end, prompt=prompt, language=language)
    hit = _read_cache(cache_path)
    if hit:
        return hit

    wav = ensure_window_wav(clip_path, start, end)
    if wav is None:
        return {
            "text": "",
            "language": language,
            "segments": [],
            "duration": 0,
            "provider": None,
            "model": None,
            "seconds": 0,
            "cached": False,
            "error": "audio_extract_failed",
        }

    out = _run_local(wav, word_timestamps=word_timestamps, prompt=prompt, language=language)
    out["window"] = {"start": float(start), "end": float(end), "clip": str(clip_path)}
    _write_cache(cache_path, out)
    return out


def confidence(result: dict) -> float:
    segs = result.get("segments") or []
    if not segs or not result.get("text"):
        return 0.0
    words = [w["p"] for s in segs for w in s.get("words", [])]
    if words:
        return round(sum(words) / len(words), 3)
    import math

    return round(math.exp(sum(s["avg_logprob"] for s in segs) / len(segs)), 3)


def is_unclear(result: dict) -> Optional[str]:
    text = (result.get("text") or "").strip()
    if len(text) < 2:
        return "nothing intelligible was heard"
    segs = result.get("segments") or []
    if segs and max(s.get("no_speech_prob", 0) for s in segs) > 0.75:
        return "mostly noise"
    conf = confidence(result)
    if conf < 0.55:
        return f"low transcription confidence ({conf:.2f})"
    return None
