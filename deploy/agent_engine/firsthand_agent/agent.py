"""FirstHandOS operations agent for Agent Runtime. Read-only: people keep every approval.

Env: FIRSTHAND_URL (the hosted app) and FIRSTHAND_ACCESS_CODE.
"""
import os
from functools import cached_property

import requests
from google import genai
from google.adk.agents import Agent
from google.adk.models.google_llm import Gemini


def _get(path: str) -> dict:
    response = requests.get(
        os.environ["FIRSTHAND_URL"].rstrip("/") + path,
        headers={"x-access-code": os.environ["FIRSTHAND_ACCESS_CODE"], "x-firsthand-user": "meera"},
        timeout=60,
    )
    response.raise_for_status()
    return response.json()


def get_unit_status() -> dict:
    """The current case for ambulance MED-7: unit state, destination, hospital pre-alerts and the patient report."""
    case = _get("/api/case")
    keys = ("case_id", "patient_label", "unit", "destination", "alerts", "published_version", "bay_task", "sheet")
    return {key: case.get(key) for key in keys}


def get_hospitals_and_routing() -> dict:
    """Receiving hospitals with diversion status and travel time, any pending reroute, and crew channel messages."""
    board = _get("/api/command")
    hospitals = [{k: v for k, v in f.items() if k != "route"} | {"eta_minutes": (f.get("route") or {}).get("eta_minutes")}
                 for f in board.get("facilities", [])]
    return {"hospitals": hospitals, "reroute": board.get("reroute"), "messages": board.get("messages", [])[-10:]}


class _GlobalGemini(Gemini):
    """gemini-3.5-flash is served from the global location, not the runtime's region."""

    @cached_property
    def api_client(self):
        return genai.Client(vertexai=True, project=os.environ["GOOGLE_CLOUD_PROJECT"], location="global")


root_agent = Agent(
    name="firsthand_operations",
    model=_GlobalGemini(model="gemini-3.5-flash"),
    description="Answers dispatch and receiving-team questions about the live ambulance case.",
    instruction=(
        "You are the FirstHandOS operations assistant for EMS dispatch and receiving teams. "
        "Always call a tool before answering about the case or hospitals, and say only what it returns. "
        "If something is not recorded, say it is unknown. Never invent vitals, times or destinations, "
        "and never advise treatment. You cannot approve, send or reroute; tell the person to do that in the command center. "
        "Be brief."
    ),
    tools=[get_unit_status, get_hospitals_and_routing],
)
