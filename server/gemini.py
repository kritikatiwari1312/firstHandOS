"""Gemini on the Gemini Enterprise Agent Platform (Vertex AI).

Uses application default credentials where they exist (Cloud Run), otherwise the signed-in gcloud CLI.
"""
from __future__ import annotations

import asyncio
import base64
import shutil
import subprocess
import threading
import time
from pathlib import Path

from google import genai
from google.genai import types

from . import config

_CLIENTS: dict[str, tuple[float, genai.Client]] = {}
_MAKING = threading.Lock()  # parallel gcloud calls collide on its credential files


def _credentials():
    import google.auth
    from google.auth.exceptions import DefaultCredentialsError
    from google.oauth2.credentials import Credentials

    try:
        return google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])[0]
    except DefaultCredentialsError:
        gcloud = shutil.which("gcloud.cmd") or shutil.which("gcloud")
        # print-access-token can hand back a nearly expired cached token; ask for one that outlives the client.
        token = subprocess.check_output(
            [gcloud, "config", "config-helper", "--min-expiry=45m", "--format=value(credential.access_token)"],
            text=True, timeout=60, stdin=subprocess.DEVNULL,
        ).strip()
        return Credentials(token)


def client(location: str = "") -> genai.Client:
    location = location or config.VERTEX_LOCATION
    with _MAKING:
        made, current = _CLIENTS.get(location, (0.0, None))
        if current is None or time.time() - made > 2400:  # gcloud tokens last an hour
            current = genai.Client(
                vertexai=True,
                project=config.VERTEX_PROJECT,
                location=location,
                credentials=_credentials(),
                http_options=types.HttpOptions(timeout=90_000),
            )
            _CLIENTS[location] = (time.time(), current)
    return current


def complete(messages: list[dict], *, temperature: float = 0, model: str | None = None) -> dict:
    """Same shape as the OpenAI-style call the app already makes."""
    contents, system = [], []
    for message in messages:
        content = message.get("content")
        items = [{"type": "text", "text": content}] if isinstance(content, str) else content or []
        parts = []
        for item in items:
            if item.get("type") == "image_url":
                header, data = item["image_url"]["url"].split(",", 1)
                parts.append(types.Part.from_bytes(data=base64.b64decode(data), mime_type=header[5:].split(";")[0]))
            else:
                parts.append(types.Part(text=item.get("text") or ""))
        if message.get("role") == "system":
            system += parts
        else:
            contents.append(types.Content(role="user", parts=parts))
    response = client().models.generate_content(
        model=model or config.VISION_MODEL,
        contents=contents,
        config=types.GenerateContentConfig(
            temperature=temperature,
            response_mime_type="application/json",
            system_instruction=system or None,
            thinking_config=types.ThinkingConfig(thinking_budget=0),
        ),
    )
    usage = response.usage_metadata
    return {
        "choices": [{"message": {"content": response.text or ""}}],
        "usage": {
            "prompt_tokens": getattr(usage, "prompt_token_count", 0) or 0,
            "completion_tokens": getattr(usage, "candidates_token_count", 0) or 0,
        },
    }


async def _live_transcribe(pcm: bytes) -> str:
    setup = types.LiveConnectConfig(
        response_modalities=["AUDIO"],
        input_audio_transcription=types.AudioTranscriptionConfig(),
        system_instruction="You transcribe a paramedic. Reply with the single word OK.",
        realtime_input_config=types.RealtimeInputConfig(
            automatic_activity_detection=types.AutomaticActivityDetection(disabled=True)
        ),
    )
    heard = []
    async with client(config.LIVE_LOCATION).aio.live.connect(model=config.LIVE_MODEL, config=setup) as session:
        await session.send_realtime_input(activity_start=types.ActivityStart())
        for i in range(0, len(pcm), 3200):
            await session.send_realtime_input(audio=types.Blob(data=pcm[i : i + 3200], mime_type="audio/pcm;rate=16000"))
        await session.send_realtime_input(activity_end=types.ActivityEnd())
        async for message in session.receive():
            content = message.server_content
            if content and content.input_transcription and content.input_transcription.text:
                heard.append(content.input_transcription.text)
            if content and content.turn_complete:
                break
    return "".join(heard).strip()


def live_transcribe(path: Path, start: float, end: float) -> str:
    """Stream a stretch of the footage audio to the Gemini Live API and return what it heard."""
    pcm = subprocess.run(
        ["ffmpeg", "-v", "error", "-ss", f"{start:.2f}", "-t", f"{end - start:.2f}", "-i", str(path),
         "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
        capture_output=True, check=True, timeout=30,
    ).stdout

    async def run():
        return await asyncio.wait_for(_live_transcribe(pcm), 20)

    return asyncio.run(run())
