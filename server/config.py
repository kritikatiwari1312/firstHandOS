"""Settings read from the environment (.env). MODEL_PROVIDER=mock turns model calls off for tests."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


# "gemini" for real calls, "mock" only for automated tests.
MODEL_PROVIDER = "mock" if _env("MODEL_PROVIDER").lower() == "mock" else "gemini"
GEMINI_MODEL = _env("VERTEX_MODEL", "gemini-3.5-flash")
VISION_MODEL = INDEX_MODEL = TEXT_MODEL = AGENT_MODEL = GEMINI_MODEL
GEMINI_API_KEY = _env("GEMINI_API_KEY") or _env("GOOGLE_API_KEY")

# Gemini on the Gemini Enterprise Agent Platform
VERTEX_PROJECT = _env("VERTEX_PROJECT", "autoreivs-app")
VERTEX_LOCATION = _env("VERTEX_LOCATION", "global")
LIVE_LOCATION = _env("LIVE_LOCATION", "us-central1")
LIVE_MODEL = _env("VERTEX_LIVE_MODEL", "gemini-live-2.5-flash-native-audio")
LOCATION = VERTEX_LOCATION
GCP_PROJECT = _env("GCP_PROJECT") or VERTEX_PROJECT

# Speech-to-text. Local faster-whisper on CPU (this machine has no usable CUDA for Whisper).
WHISPER_MODEL = _env("WHISPER_MODEL", "large-v3-turbo")
WHISPER_DEVICE = _env("WHISPER_DEVICE", "cpu")
WHISPER_COMPUTE = _env("WHISPER_COMPUTE", "int8")
WHISPER_DOWNLOAD_ROOT = _env("WHISPER_DOWNLOAD_ROOT", "D:/AI/Models/cache/huggingface/hub")
CUDA_DLL_DIR = _env("CUDA_DLL_DIR")

TTS_VOICE = _env("TTS_VOICE", "en-US-JennyNeural")

HOST = _env("HOST", "127.0.0.1")
PORT = int(_env("PORT", "8000"))
SECRET = _env("SESSION_SECRET", "firsthandos-local-demo-secret")
ALERT_TIMEOUT_SECONDS = int(_env("ALERT_TIMEOUT_SECONDS", "90"))

DATA_DIR = Path(_env("DATA_DIR") or (PROJECT_ROOT / "data"))
if not DATA_DIR.is_absolute():
    DATA_DIR = (PROJECT_ROOT / DATA_DIR).resolve()
CASE_DB = DATA_DIR / _env("CASE_DB_NAME", "case.sqlite")
CACHE_DIR = DATA_DIR / "cache"
# Prefer data/runtime/frames — data/frames was historically a leftover JPEG file on Windows
_FRAMES_CANDIDATE = DATA_DIR / "runtime" / "frames"
FRAMES_DIR = _FRAMES_CANDIDATE if not (DATA_DIR / "frames").is_file() else _FRAMES_CANDIDATE
RUNS_DIR = DATA_DIR / "runs"
UPLOADS_DIR = DATA_DIR / "uploads"
SOURCES_DIR = PROJECT_ROOT / "data" / "sources"
MEDIA_DIR = PROJECT_ROOT / "media"
# Footage dirs — active dir is set by incidents.apply_incident (default: stroke)
STROKE_FOOTAGE_DIR = PROJECT_ROOT / "data" / "footage" / "stroke"
FINAL_FOOTAGE_DIR = PROJECT_ROOT / "data" / "footage" / "final"
FOOTAGE_DIR = STROKE_FOOTAGE_DIR if STROKE_FOOTAGE_DIR.exists() else (FINAL_FOOTAGE_DIR if FINAL_FOOTAGE_DIR.exists() else MEDIA_DIR / "footage")
FOOTAGE_MANIFEST = FOOTAGE_DIR / "manifest.json"
AUDIO_DIR = MEDIA_DIR / "audio"
SCENARIO_DIR = PROJECT_ROOT / "scenario"
SCENARIO_FILE = SCENARIO_DIR / "stroke.json"
if not SCENARIO_FILE.exists():
    SCENARIO_FILE = SCENARIO_DIR / "scenario.json"
ROUTES_FILE: Path | None = PROJECT_ROOT / "data" / "geo" / "routes-virginia-beach-osrm.json"
ACTIVE_INCIDENT_ID = "vb-stroke"
INCIDENT_INSTRUCTION_KEY = "stroke"
FRONTEND_DIST = PROJECT_ROOT / "frontend" / "dist"

def model_ready() -> bool:
    return MODEL_PROVIDER == "gemini"


def gemini_ready() -> bool:
    return bool(GEMINI_API_KEY)


def model_label(model: str) -> str:
    return model.rsplit("/", 1)[-1]
