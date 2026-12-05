"""Run the FirstHandOS incident agent.

The agent model is Gemini.
The tools and version checks are the same ones the HTTP routes use.
"""

from __future__ import annotations

import uuid

from google.genai import types

from . import config
from .instructions import instruction_for_active
from .tools import ADK_TOOLS

APP_NAME = "firsthandos"


def _plain(value):
    if isinstance(value, dict):
        return {str(key): _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def _event_parts(event) -> tuple[list[str], list[dict], list[dict]]:
    texts: list[str] = []
    calls: list[dict] = []
    responses: list[dict] = []
    content = getattr(event, "content", None)
    for part in getattr(content, "parts", None) or []:
        if getattr(part, "text", None):
            texts.append(part.text)
        call = getattr(part, "function_call", None)
        if call and getattr(call, "name", None):
            calls.append({"name": call.name, "args": _plain(dict(call.args or {}))})
        response = getattr(part, "function_response", None)
        if response and getattr(response, "name", None):
            responses.append({"name": response.name, "response": _plain(response.response)})
    return texts, calls, responses


def _model():
    from functools import cached_property

    from google.adk.models.google_llm import Gemini

    from . import gemini

    class PlatformGemini(Gemini):
        @cached_property
        def api_client(self):
            return gemini.client()

    return PlatformGemini(model=config.GEMINI_MODEL)


async def run_agent(message: str) -> dict:
    message = (message or "").strip()
    if not message:
        return {"ok": False, "error": "message_required", "message": "Say what the crew needs."}
    if config.MODEL_PROVIDER == "gemini" and not config.VERTEX_PROJECT:
        return {"ok": False, "error": "unavailable", "message": "Gemini is not configured.", "runtime": "local"}

    from google.adk import Agent, Runner
    from google.adk.sessions import InMemorySessionService

    agent = Agent(
        name="firsthand_incident",
        model=_model(),
        instruction=instruction_for_active(),
        tools=list(ADK_TOOLS),
    )
    session_service = InMemorySessionService()
    session_id = f"run-{uuid.uuid4().hex[:12]}"
    await session_service.create_session(app_name=APP_NAME, user_id="responder", session_id=session_id)
    runner = Runner(app_name=APP_NAME, agent=agent, session_service=session_service)
    content = types.Content(role="user", parts=[types.Part(text=message)])
    texts: list[str] = []
    tool_calls: list[dict] = []
    pending: dict[str, dict] = {}
    try:
        async for event in runner.run_async(
            user_id="responder",
            session_id=session_id,
            new_message=content,
        ):
            said, calls, responses = _event_parts(event)
            texts.extend(said)
            for call in calls:
                pending[call["name"]] = call
            for response in responses:
                call = pending.pop(response["name"], {"name": response["name"], "args": {}})
                call["response"] = response["response"]
                tool_calls.append(call)
    except Exception as exc:  # noqa: BLE001
        detail = f"{exc.__class__.__name__}: {exc}"
        return {
            "ok": False,
            "runtime": "local",
            "provider": config.MODEL_PROVIDER,
            "model": config.GEMINI_MODEL,
            "error": "agent_failed",
            "message": detail[:800],
            "texts": texts,
            "tool_calls": tool_calls,
        }
    return {
        "ok": bool(tool_calls),
        "runtime": "local",
        "provider": config.MODEL_PROVIDER,
        "model": config.GEMINI_MODEL,
        "texts": texts,
        "tool_calls": tool_calls,
        "message": " ".join(texts).strip() or ("The agent used a case tool." if tool_calls else "The agent did not use a tool."),
    }
