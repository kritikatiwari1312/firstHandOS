"""A visitor's own clip: one Gemini request over its sound and sampled frames. Nothing is kept."""
from __future__ import annotations

import json
import re
import subprocess
import tempfile
import time
from pathlib import Path

from fastapi import APIRouter, File, Header, Request, UploadFile
from google import genai
from google.genai import types

from . import auth, config, gemini, limits
from .errors import CaseError

MAX_BYTES = 30 * 1024 * 1024  # Cloud Run refuses larger requests
MAX_SECONDS = 61
PER_ACCOUNT, ALL_ACCOUNTS = 5, 60  # per day, on our quota

router = APIRouter()

PROMPT = (
    "This is the sound and sampled frames of a short clip, as an ambulance body camera would record it. "
    "Return only JSON with these keys: "
    '"transcript": [{"t": start second, "speaker": "short name", "text": "words said"}], '
    '"facts": [{"t": second, "label": "Complaint|Onset|Blood glucose|Stroke screen|Care|Transport|History", "value": "short", "quote": "exact words"}], '
    '"scene": [{"t": second of the frame, "text": "one factual sentence, max 14 words"}], '
    '"readings": [{"t": second, "field": "HR|SpO2|BP|RR|TEMP", "value": "as displayed"}], '
    '"report": {"identity": F, "location": F, "onset": F, "chief": F, "fast": F, "care": F, "destination": F, "eta": F} '
    'where F is {"t": second it became known, "value": "short"} or null when not said or clearly seen '
    '(chief = main complaint, fast = stroke or neuro findings including glucose, care = what the crew did or plans), '
    '"causes": [{"name": "short condition", "likelihood": "leading|possible|less likely", "supports": ["captured fact"], "check": ["missing check"]}] '
    'with at most 4 causes the receiving team may consider, empty if nothing clinical was captured; never recommend drugs, doses or a destination. '
    "Facts come only from words actually said, readings only from a monitor clearly legible in a frame. "
    "Include every clinical statement said, screens and tests done too. Never infer or invent. Use an empty list when there is nothing. Do not identify any person."
)


def _run(*args: str) -> bytes:
    try:
        return subprocess.run(args, capture_output=True, check=True, timeout=120).stdout
    except (subprocess.SubprocessError, OSError):
        raise CaseError(422, "unreadable", "That file could not be read as a video.")


def _duration(path: Path) -> float:
    # Browser recordings often carry no duration, so measure by decoding.
    out = subprocess.run(["ffmpeg", "-i", str(path), "-f", "null", "-"], capture_output=True, timeout=120).stderr.decode(errors="ignore")
    stamps = re.findall(r"time=(\d+):(\d+):([\d.]+)", out)
    if not stamps:
        raise CaseError(422, "unreadable", "That file could not be read as a video.")
    h, m, s = stamps[-1]
    return int(h) * 3600 + int(m) * 60 + float(s)


def _parts(path: Path, seconds: float, folder: Path) -> list:
    parts = []
    sound = folder / "sound.mp3"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", "16000", "-b:a", "48k", str(sound)], timeout=120)
    if sound.exists() and sound.stat().st_size:
        parts += [types.Part(text="Sound of the clip:"), types.Part.from_bytes(data=sound.read_bytes(), mime_type="audio/mp3")]
    count = max(1, min(14, int(seconds // 4) + 1))
    for i in range(count):
        t = round(seconds * (i + 0.5) / count, 1)
        jpeg = _run("ffmpeg", "-loglevel", "error", "-ss", str(t), "-i", str(path), "-frames:v", "1", "-vf", "scale='min(1280,iw)':-2",
                    "-f", "image2pipe", "-vcodec", "mjpeg", "-")
        if jpeg:
            parts += [types.Part(text=f"Frame at {t} seconds:"), types.Part.from_bytes(data=jpeg, mime_type="image/jpeg")]
    return parts


def _ask(parts: list, own_key: str) -> dict:
    try:
        client = genai.Client(api_key=own_key, http_options=types.HttpOptions(timeout=90_000)) if own_key else gemini.client()
        response = client.models.generate_content(
            model=config.GEMINI_MODEL,
            contents=[types.Content(role="user", parts=[*parts, types.Part(text=PROMPT)])],
            config=types.GenerateContentConfig(temperature=0, response_mime_type="application/json",
                                               thinking_config=types.ThinkingConfig(thinking_budget=0)),
        )
        found = json.loads(response.text or "{}")
        if isinstance(found, list):  # now and then the object arrives wrapped in a list
            found = next((x for x in found if isinstance(x, dict)), None)
        if not isinstance(found, dict):
            raise ValueError("unexpected shape")
        return found
    except Exception as exc:  # noqa: BLE001 - never echo the provider's message: it can carry the key
        code = getattr(exc, "code", None)
        if own_key and code in {400, 401, 403}:
            raise CaseError(422, "bad_key", "Gemini did not accept that key.")
        print(f"Upload analysis failed: {exc.__class__.__name__} {code}")
        raise CaseError(503, "busy", "Gemini is busy or slow right now. Try again, or use your own Gemini key.")


def _clean(items, keys: tuple, seconds: float) -> list[dict]:
    out = []
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        try:
            t = min(max(float(item.get("t") or 0), 0), seconds)
        except (TypeError, ValueError):
            t = 0.0
        row = {k: str(item.get(k) or "")[:300] for k in keys}
        if row[keys[-1]]:
            out.append({"t": round(t, 1), **row})
    return sorted(out[:80], key=lambda r: r["t"])


def account(request: Request) -> str:
    """Uploads need a signed-in Google account (or sign-in switched off, for local work)."""
    if not auth.enabled():
        return "local"
    current = auth.session(request) or {}
    if not current.get("user") or current.get("user") == "guest":
        raise CaseError(403, "sign_in", "Sign in with Google to use your own recording.")
    return current["user"]


@router.post("/api/upload")
def upload(request: Request, file: UploadFile = File(...), x_gemini_key: str = Header(default="")):
    who = account(request)
    key = x_gemini_key.strip()
    started = time.time()
    data = file.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise CaseError(413, "too_large", "Keep the clip under 30 MB.")
    with tempfile.TemporaryDirectory() as tmp:  # removed as soon as the answer is ready
        folder = Path(tmp)
        path = folder / "clip"
        path.write_bytes(data)
        seconds = _duration(path)
        if seconds > MAX_SECONDS:
            raise CaseError(422, "too_long", "Keep the clip to 60 seconds or less.")
        allowed = limits.take(("upload", who), PER_ACCOUNT * (3 if key else 1), 86400)
        if not allowed or (not key and not limits.take(("uploads",), ALL_ACCOUNTS, 86400)):
            raise CaseError(429, "limit", "Today's upload limit is reached. Your own Gemini key may still work.")
        found = _ask(_parts(path, seconds, folder), key)
    report = {}
    for name, item in (found.get("report") if isinstance(found.get("report"), dict) else {}).items():
        row = _clean([item], ("value",), seconds)
        if row:
            report[name] = row[0]
    causes = [
        {"name": str(c["name"])[:60],
         "likelihood": c.get("likelihood") if c.get("likelihood") in ("leading", "possible", "less likely") else "possible",
         "supports": [str(x)[:90] for x in (c.get("supports") or [])[:4]],
         "check": [str(x)[:90] for x in (c.get("check") or [])[:3]]}
        for c in (found.get("causes") or [])[:4] if isinstance(c, dict) and c.get("name")
    ]
    return {
        "report": report,
        "causes": causes,
        "seconds": round(seconds, 1),
        "took": round(time.time() - started, 1),
        "own_key": bool(key),
        "transcript": _clean(found.get("transcript"), ("speaker", "text"), seconds),
        "facts": _clean(found.get("facts"), ("label", "quote", "value"), seconds),
        "scene": _clean(found.get("scene"), ("text",), seconds),
        "readings": _clean(found.get("readings"), ("field", "value"), seconds),
    }
