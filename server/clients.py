"""Gemini clients for the Enterprise platform and the developer API fallback."""

from __future__ import annotations

import os
import subprocess
from functools import lru_cache

from google import genai
from google.genai import types

from . import config

_TIMEOUT_MS = 90_000


def _http() -> types.HttpOptions:
    return types.HttpOptions(timeout=_TIMEOUT_MS)


@lru_cache(maxsize=1)
def resolve_project() -> str:
    if config.GCP_PROJECT:
        return config.GCP_PROJECT
    if os.getenv("FIRSTHAND_SKIP_GCLOUD") == "1":
        return ""
    try:
        completed = subprocess.run(
            ["gcloud", "config", "get-value", "project"],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    project = (completed.stdout or "").strip()
    if project in {"", "(unset)"}:
        return ""
    return project


def enterprise_client(project: str | None = None):
    chosen = project or resolve_project()
    if not chosen:
        raise RuntimeError("No Google Cloud project is configured for Gemini Enterprise.")
    return genai.Client(
        enterprise=True,
        project=chosen,
        location=config.LOCATION,
        http_options=_http(),
    )


def developer_client():
    if not config.GEMINI_API_KEY:
        raise RuntimeError("No Gemini API key is configured.")
    return genai.Client(api_key=config.GEMINI_API_KEY, http_options=_http())


def get_client():
    """Client used for frame reading. Prefer a configured key so the local demo runs."""
    if config.GEMINI_API_KEY:
        return developer_client(), "developer"
    project = resolve_project()
    if project and os.getenv("FIRSTHAND_SKIP_VERTEX") != "1":
        return enterprise_client(project), "vertex"
    return None, "unavailable"


def live_candidates():
    """Enterprise Live first, then the developer Live model named in the environment."""
    if os.getenv("FIRSTHAND_SKIP_VERTEX") != "1":
        project = resolve_project()
        if project:
            yield "vertex", enterprise_client(project), config.GEMINI_LIVE_VERTEX_MODEL
    if config.GEMINI_API_KEY:
        yield "developer", developer_client(), config.GEMINI_LIVE_MODEL
