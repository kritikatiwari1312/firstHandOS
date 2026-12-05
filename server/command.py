"""Command center: hospital diversion, reroute approval and the dispatcher-medic thread.

Gemini only words the reason. The hospital is picked by stated rules, the dispatcher approves,
and nothing is re-sent until the medic confirms.
"""
from __future__ import annotations

import re

from . import config, scenario, tools
from .errors import CaseError
from .store import get_store


def _board(state: dict) -> dict:
    return state.setdefault("command", {"diverted": [], "reroute": None, "messages": []})


def _say(store, state, sender: str, text: str) -> None:
    _board(state)["messages"].append({"from": sender, "text": text, "at": store._now(state)})


def facilities() -> list[dict]:
    """Scenario hospitals with the diversions reported during this case applied."""
    diverted = set((get_store().get().get("command") or {}).get("diverted") or [])
    out = []
    for item in scenario.facilities():
        if item["id"] in diverted:
            item = {**item, "simulated_status": {**item["simulated_status"], "diversion": True}}
        out.append(item)
    return out


def view() -> dict:
    board = get_store().get().get("command") or {}
    return {"facilities": facilities(), "reroute": board.get("reroute"), "messages": board.get("messages") or []}


def _minutes(f: dict) -> int:
    return round((f.get("route") or {}).get("eta_minutes") or 99)


def _reason(old: dict, new: dict, fallback: str) -> tuple[str, str]:
    if not config.model_ready():
        return fallback, "rules"
    from .live import _ask_json

    facts = {"diverted": old["name"], "proposed": new["name"], "minutes": _minutes(new), "status": new["simulated_status"]}
    prompt = (
        "A dispatcher is reviewing an ambulance reroute for a stroke patient. In one plain sentence under 25 words, "
        "say why the proposed hospital fits, using only these facts, no advice. Return JSON {\"reason\":\"...\"}.\n"
    )
    try:
        text = str(_ask_json([{"type": "text", "text": prompt + str(facts)}], model=config.TEXT_MODEL).get("reason") or "")
    except Exception:  # noqa: BLE001 - the rule-based wording still stands
        text = ""
    return (text[:200], "gemini" if config.MODEL_PROVIDER == "gemini" else "model") if text else (fallback, "rules")


def set_diversion(facility_id: str, on: bool, actor: dict) -> dict:
    store = get_store()
    target = scenario.facility(facility_id)
    if target is None:
        raise CaseError(404, "not_found", "Unknown facility.")

    def mark(state: dict) -> None:
        board = _board(state)
        if on and facility_id not in board["diverted"]:
            board["diverted"].append(facility_id)
        if not on and facility_id in board["diverted"]:
            board["diverted"].remove(facility_id)
        if not on and (board["reroute"] or {}).get("from_id") == facility_id and board["reroute"]["status"] != "done":
            board["reroute"] = None
        store._activity(state, "system", f"{target['short']} {'is on diversion' if on else 'is accepting again'}")

    store.mutate(mark)
    destination = store.get().get("destination")
    if on and destination and destination["facility_id"] == facility_id:
        _propose(target)
    return view()


def _propose(old: dict) -> None:
    store = get_store()
    fits = sorted(
        (f for f in facilities() if not f["simulated_status"]["diversion"]
         and f["simulated_status"].get("stroke_ready") and f["simulated_status"].get("ct") == "available"),
        key=_minutes,
    )
    if not fits:
        store.log("system", "No other stroke-ready hospital with CT available")
        return
    new = fits[0]
    neuro = ", neurology on call" if new["simulated_status"].get("neuro_on_call") else ""
    fallback = f"Nearest stroke-ready hospital with CT available{neuro}."
    reason, source = _reason(old, new, fallback)

    def fn(state: dict) -> None:
        _board(state)["reroute"] = {
            "status": "proposed", "from_id": old["id"], "from_short": old["short"],
            "to_id": new["id"], "to_short": new["short"], "to_name": new["name"],
            "eta_minutes": _minutes(new), "reason": reason, "reason_source": source,
        }

    store.mutate(fn)


def approve_reroute(actor: dict) -> dict:
    store = get_store()

    def fn(state: dict) -> None:
        reroute = _board(state)["reroute"]
        if not reroute or reroute["status"] != "proposed":
            raise CaseError(409, "no_proposal", "There is no reroute waiting for approval.")
        reroute["status"] = "awaiting_medic"
        reroute["approved_by"] = actor["name"]
        reroute["approved_at"] = store._now(state)
        _say(store, state, "dispatch",
             f"{reroute['from_short']} is on diversion. Reroute to {reroute['to_name']}, "
             f"{reroute['eta_minutes']} minutes. Confirm?")

    store.mutate(fn)
    return view()


def message(text: str, actor: dict) -> dict:
    store = get_store()
    text = text.strip()[:200]
    if not text:
        raise CaseError(422, "empty_message", "Write a message first.")
    store.mutate(lambda state: _say(store, state, "dispatch", text))
    return view()


def medic_reply(text: str, actor: dict):
    """The medic's answer to a reroute. None when the words are about something else."""
    store = get_store()
    reroute = (store.get().get("command") or {}).get("reroute")
    if not reroute or reroute["status"] != "awaiting_medic":
        return None
    yes = re.match(r"\W*(confirm(ed)?|yes|copy|approved)\b", text.lower())
    no = re.match(r"\W*(no|negative|decline|hold|cancel)\b", text.lower())
    if not yes and not no:
        return None
    if yes:
        store.choose_destination(reroute["to_id"], actor)
        number = tools.responder_draft(reroute["eta_minutes"], actor=actor, via="voice")["version"]
        tools.responder_approve(number, actor=actor, phrase=text, via="voice")
        reply = f"Rerouted. Pre-alert sent to {reroute['to_short']}."
    else:
        reply = f"Held. Still going to {reroute['from_short']}. Dispatch told."

    def fn(state: dict) -> None:
        _board(state)["reroute"]["status"] = "done" if yes else "declined"
        _board(state)["reroute"]["answered_at"] = store._now(state)
        _board(state)["reroute"]["answered_by"] = actor["name"]
        _say(store, state, "medic", text.strip())
        _say(store, state, "fhos", reply)

    store.mutate(fn)
    return {"intent": "reroute", "reply": reply}
