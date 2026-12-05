"""FirstHandOS local server — FastAPI API + built React console."""

from __future__ import annotations

import asyncio
import threading
import json
import time
from pathlib import Path

from fastapi import FastAPI, File, Header, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import auth, cloud, gps, limits, uploads
from .cases import CASE
from . import config, incidents, scenario, tools
from .cost import summarize
from .errors import CaseError
from .models import (
    AckRequest,
    ActivateRequest,
    AgentRunRequest,
    ApproveRequest,
    AskRequest,
    BayRequest,
    ClipSelectRequest,
    ClockRequest,
    DestinationRequest,
    EvidencePropose,
    EvidenceReview,
    FollowupRequest,
    FootageTranscribeRequest,
    FrameIn,
    IncidentSelectRequest,
    PanelRequest,
    PrepareRequest,
    UnitStateRequest,
)
from .store import get_store, reset_singleton

app = FastAPI(title="FirstHandOS", version="0.3.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def _startup():
    incidents.ensure_active()
    # Warm Whisper + pre-transcribe all manifest windows into disk cache (background).
    if config.MODEL_PROVIDER != "mock":
        import threading

        def _warm_and_prewarm():
            try:
                report = tools.prewarm_all_manifest_windows()
                print(
                    f"[stt] prewarm done in {report.get('seconds')}s · "
                    f"{len(report.get('clips') or [])} clip(s)",
                    flush=True,
                )
            except Exception as exc:  # noqa: BLE001
                print(f"[stt] prewarm failed: {exc}", flush=True)

        threading.Thread(target=_warm_and_prewarm, name="stt-prewarm-all", daemon=True).start()


app.include_router(auth.router)
app.include_router(uploads.router)


@app.middleware("http")
async def require_sign_in(request: Request, call_next):
    if not auth.allowed(request):
        return JSONResponse(status_code=401, content={"error": "sign_in_required"})
    visitor = (auth.session(request) or {}).get("case") or ""
    if request.method == "POST" and not limits.allow(request.url.path, visitor):
        return JSONResponse(status_code=429, content={"error": "limit", "message": "This run has reached its limit. Try again later."})
    CASE.set(visitor)
    return await call_next(request)


@app.exception_handler(CaseError)
async def case_error(_, exc: CaseError):
    return JSONResponse(status_code=exc.status, content=exc.body())


def _actor(x_firsthand_user: str = "", x_firsthand_role: str = "") -> dict:
    if x_firsthand_user:
        user = scenario.user(x_firsthand_user)
        if user:
            return user
        raise CaseError(403, "forbidden", f"Unknown user {x_firsthand_user}.")
    # Legacy role header mapping
    if x_firsthand_role == "responder":
        return scenario.user("ravi") or {"id": "ravi", "name": "Alex Rivera", "role": "crew"}
    if x_firsthand_role == "receiving_nurse":
        return scenario.user("priya") or {"id": "priya", "name": "Sam Okonkwo", "role": "hospital", "facility_id": "vbgh"}
    if x_firsthand_role == "dispatch":
        return scenario.user("meera") or {"id": "meera", "name": "Jordan Lee", "role": "dispatch"}
    raise CaseError(403, "forbidden", "Send X-Firsthand-User (ravi|meera|priya|…).")


def _require(actor: dict, roles: set[str]) -> dict:
    if actor.get("role") not in roles:
        raise CaseError(403, "forbidden", "This role cannot do that.")
    return actor


# ------------------------------------------------------------------ health / scenario
@app.get("/api/health")
def health():
    from .providers import stt as stt_provider

    return {
        "ok": True,
        "synthetic": True,
        "case_id": scenario.CASE["case_id"],
        "incident_id": config.ACTIVE_INCIDENT_ID,
        "model_provider": config.MODEL_PROVIDER,
        "model_configured": config.model_ready(),
        "model": config.model_label(config.VISION_MODEL) if config.model_ready() else None,
        "agent_model": config.model_label(config.AGENT_MODEL) if config.model_ready() else None,
        "stt": stt_provider.status,
        "gemini_live": "out_of_scope",
        "adk": "local",
        "persistence": cloud.status(),
        "footage_dir": str(config.FOOTAGE_DIR),
        "development_note": f"Frame reading uses {config.MODEL_PROVIDER}. STT is local faster-whisper CPU/int8. Facts from runtime observations only.",
    }


@app.get("/api/incidents")
def list_incidents():
    return {
        "active": config.ACTIVE_INCIDENT_ID,
        "incidents": incidents.list_incidents(),
    }


@app.post("/api/incidents/select")
def select_incident(body: IncidentSelectRequest, x_firsthand_user: str = Header(default=""), x_firsthand_role: str = Header(default="")):
    _require(_actor(x_firsthand_user, x_firsthand_role), {"crew", "dispatch"})
    item = incidents.apply_incident(body.incident_id)
    reset_singleton()
    store = get_store()
    store.reset()
    return {"ok": True, "incident": item, "case": store.public_view(), "scenario_case_id": scenario.CASE["case_id"]}


@app.get("/api/scenario")
def get_scenario():
    return {
        "case": {k: scenario.CASE[k] for k in scenario.CASE if k != "users"},
        "users": list(scenario.USERS.values()),
        "facilities": scenario.facilities(),
        "clips": scenario.clips(),
        "playlist": scenario.playlist(),
        "duration_seconds": scenario.duration_seconds(),
        "footage_manifest": scenario.footage_manifest(),
        "handover_sheet": scenario.handover_sheet_template(),
        "statements": [
            {k: v for k, v in s.items() if k != "path"} | {"url": f"/media/audio/{s['file']}"}
            for s in scenario.statements()
        ],
        "utterances": scenario.utterances(),
        "patient": scenario.patient_bundle(),
        "location": scenario.CASE.get("location"),
        "simulation_notice": scenario.CASE.get("simulation_notice"),
        "incident_id": config.ACTIVE_INCIDENT_ID,
        "incidents": incidents.list_incidents(),
    }


# ------------------------------------------------------------------ case
@app.get("/api/case")
def get_case(x_firsthand_user: str = Header(default=""), x_firsthand_role: str = Header(default="")):
    actor = _actor(x_firsthand_user, x_firsthand_role)
    store = get_store()
    store.log_access(actor, "case", True, "read")
    return store.public_view()


@app.post("/api/case/reset")
def reset_case(x_firsthand_user: str = Header(default=""), x_firsthand_role: str = Header(default="")):
    _require(_actor(x_firsthand_user, x_firsthand_role), {"crew", "dispatch"})
    return get_store().reset()


@app.post("/api/clip")
def set_clip(body: ClipSelectRequest, x_firsthand_user: str = Header(default=""), x_firsthand_role: str = Header(default="")):
    _require(_actor(x_firsthand_user, x_firsthand_role), {"crew"})
    out = get_store().set_clip(body.clip)
    # Transcribe ahead of playback so sheet lines appear on time (skip in mock tests)
    if config.MODEL_PROVIDER != "mock":
        import threading

        def _pw():
            try:
                tools.prewarm_clip_transcription(body.clip)
            except Exception:  # noqa: BLE001
                pass

        threading.Thread(target=_pw, name="stt-prewarm", daemon=True).start()
    return out


@app.post("/api/panel")
def set_panel(body: PanelRequest, x_firsthand_user: str = Header(default=""), x_firsthand_role: str = Header(default="")):
    _actor(x_firsthand_user, x_firsthand_role)
    return get_store().set_panel(body.panel, reason=body.reason, focus=body.focus)


# ------------------------------------------------------------------ unit
@app.post("/api/unit/activate")
def activate_unit(body: ActivateRequest, x_firsthand_user: str = Header(default=""), x_firsthand_role: str = Header(default="")):
    _actor(x_firsthand_user, x_firsthand_role)
    unit = get_store().activate_unit(reason=body.reason, confidence=body.confidence, pre_roll_retained=body.pre_roll_retained)
    return {"ok": True, "unit": unit}


@app.post("/api/unit/state")
def unit_state(body: UnitStateRequest, x_firsthand_user: str = Header(default=""), x_firsthand_role: str = Header(default="")):
    _actor(x_firsthand_user, x_firsthand_role)
    return {"ok": True, "unit": get_store().set_unit_state(body.state, reason=body.reason)}


@app.post("/api/unit/discard")
def unit_discard(x_firsthand_user: str = Header(default=""), x_firsthand_role: str = Header(default="")):
    _require(_actor(x_firsthand_user, x_firsthand_role), {"crew"})
    return {"ok": True, "unit": get_store().discard_unit()}


# ------------------------------------------------------------------ evidence / ask
@app.post("/api/evidence")
def propose_evidence(body: EvidencePropose, x_firsthand_user: str = Header(default=""), x_firsthand_role: str = Header(default="")):
    _require(_actor(x_firsthand_user, x_firsthand_role), {"crew"})
    return get_store().add_evidence(body.model_dump())


@app.post("/api/evidence/{evidence_id}/review")
def review_evidence(evidence_id: str, body: EvidenceReview, x_firsthand_user: str = Header(default=""), x_firsthand_role: str = Header(default="")):
    actor = _require(_actor(x_firsthand_user, x_firsthand_role), {"crew"})
    return get_store().review_evidence(evidence_id, body.decision, actor, channel=body.channel)


@app.post("/api/ask")
async def ask(body: AskRequest, x_firsthand_user: str = Header(default=""), x_firsthand_role: str = Header(default="")):
    actor = _require(_actor(x_firsthand_user, x_firsthand_role), {"crew"})
    store = get_store()
    store.count("voice_turns")
    store.caption(actor["name"], body.message, kind="heard")
    # Intent routing without requiring the agent for the critical demo path
    msg = body.message.strip()
    low = msg.lower()
    result: dict
    state = store.get()
    proposed = next((e for e in reversed(state["evidence"]) if e.get("status") == "proposed"), None)

    # Evidence approval must win over draft-approve (utterance: "evidence approve")
    approve_evidence = bool(
        proposed
        and any(k in low for k in ("evidence", "सही", "sahi", "reading", "source", "yeh", "ये", "looks right"))
        and any(k in low for k in ("approve", "haan", "हाँ", "theek", "ठीक", "karo", "करो", "yes"))
    )
    # Pure draft send phrases without "evidence"
    approve_draft = (
        not approve_evidence
        and any(k in low for k in ("approve", "bhej", "भेज", "haan", "हाँ", "theek", "ठीक", "send"))
        and "evidence" not in low
    )

    if approve_evidence and proposed:
        result = store.review_evidence(proposed["id"], "approved", actor, channel="voice")
        reply = f"Evidence approved · {proposed.get('label') or 'source'}."
        result = {"ok": True, "evidence": result}
    elif any(
        k in low
        for k in (
            "monitor", "source", "spo2", "reading", "dikhao", "दिखा", "क्या था",
            "see", "scene", "patient", "look", "visible", "assess", "stroke", "fast",
        )
    ) and not approve_evidence:
        result = tools.retrieve_source_evidence(msg, played_through=body.played_through_seconds)
        if result.get("fields"):
            bits = [f"{k}={v.get('value')}" for k, v in (result.get("fields") or {}).items() if v and v.get("value") not in (None, "Unknown")]
            reply = result.get("observation") or (", ".join(bits) if bits else "Observation captured.")
        else:
            reply = result.get("observation") or ("Unknown — not clear in the footage." if result.get("unknown") else result.get("message") or result.get("detail") or "No observation.")
    elif any(k in low for k in ("witness", "neighbour", "bystander", "gira", "girte", "accident", "bataaya", "बताया")):
        result = tools.attach_witness_report()
        if result.get("skipped"):
            reply = "No bystander statement in this footage. Onset time remains Unknown."
        else:
            reply = result.get("observation") or (
                f"Heard: {result.get('transcript')}" if result.get("transcript") else "Nothing intelligible in audio. Onset time remains Unknown."
            )
    elif any(
        k in low
        for k in (
            "history", "allergy", "बीमारी", "earlier", "before", "statement",
            "memory", "what did", "patient history", "last contact", "onset",
        )
    ) and not any(k in low for k in ("witness", "neighbour", "bystander", "gira", "girte")):
        result = tools.search_incident_memory(msg)
        reply = result.get("message") or "No match in earlier scenes or history."
    elif any(k in low for k in ("hospital", "destination", "options", "jagah", "जगह", "vbgh", "virginia beach", "general", "choose")):
        # Allow voice to pick a named hospital
        chosen = None
        for f in scenario.facilities():
            tokens = {f["id"], f["short"].lower(), f["name"].lower(), *(f["short"].lower().split())}
            if any(t and t in low for t in tokens):
                chosen = f
                break
        if "virginia beach general" in low or "vb general" in low or "vbgh" in low:
            chosen = scenario.facility("vbgh")
        if chosen:
            dest = store.choose_destination(chosen["id"], actor)
            store.set_panel("handover", reason="Destination chosen")
            reply = f"Destination set to {chosen['short']}. Ready to draft the handover."
            result = {"ok": True, "destination": dest, "message": reply}
        else:
            store.set_panel("destination", reason="Hospital options asked")
            from . import command

            fac = command.facilities()  # includes diversions reported during this case
            reply = "Options: " + "; ".join(
                f"{f['short']} · road ETA ~{f.get('route', {}).get('eta_minutes', '?')} min · beds {f['simulated_status']['ed_beds']} · diversion {'yes' if f['simulated_status'].get('diversion') else 'no'}"
                for f in fac
            )
            result = {"ok": True, "facilities": fac, "message": reply}
    elif any(k in low for k in ("draft", "handover", "eta", "minute", "बारह", "पाँच", "paanch", "ruko", "रुको")):
        import re
        nums = [int(x) for x in re.findall(r"\d+", msg)]
        hindi = {"बारह": 12, "पाँच": 5, "पांच": 5, "paanch": 5, "twelve": 12, "five": 5}
        for word, val in hindi.items():
            if word in low:
                nums.append(val)
        eta = nums[-1] if nums else 12
        if not store.get().get("destination"):
            store.set_panel("destination", reason="Need a hospital before drafting")
            result = {"ok": False, "error": "no_destination", "message": "Choose a receiving hospital first."}
            reply = result["message"]
        else:
            try:
                result = tools.responder_draft(eta, actor=actor, via="voice")
                reply = result.get("readback") or f"Draft v{result.get('version')} · ETA {eta} min"
            except CaseError as exc:
                result = {"ok": False, **exc.body()}
                reply = exc.message
    elif approve_draft:
        state = store.get()
        prepared = next((v for v in reversed(state["versions"]) if v["status"] == "prepared"), None)
        if not prepared:
            if proposed:
                result = store.review_evidence(proposed["id"], "approved", actor, channel="voice")
                reply = f"Evidence approved · {proposed.get('label') or 'source'}."
                result = {"ok": True, "evidence": result}
            else:
                result = {"ok": False, "message": "No prepared draft to approve. Choose a hospital and draft first."}
                reply = result["message"]
        else:
            try:
                result = tools.responder_approve(prepared["version"], actor=actor, phrase=msg, via="voice")
                reply = f"Published v{prepared['version']} to {prepared['destination']['short']}."
            except CaseError as exc:
                result = {"ok": False, **exc.body()}
                reply = exc.message
    elif any(k in low for k in ("status", "bay", "confirm", "ack")):
        result = tools.query_hospital_status()
        reply = result.get("message") or json.dumps({k: result.get(k) for k in ("published", "bay_task", "alerts") if k in result}, ensure_ascii=False)[:400]
    elif any(k in low for k in ("band karo", "stop", "false alarm")):
        result = {"ok": True, "unit": store.discard_unit()}
        reply = "Stopped. Pre-roll discarded." if "false" in low else "Stopped recording."
    else:
        # Fall through to ADK agent when configured
        from .agent_runner import run_agent
        result = await run_agent(msg)
        reply = result.get("message") or "I did not catch that. Ask about the scene, draft, or hospital."

    store.caption("FirstHandOS", reply, kind="reply")
    store.log("agent", reply[:200])
    return {"ok": bool(result.get("ok", True)), "reply": reply, "result": result, "case": store.public_view()}


@app.post("/api/agent/run")
async def agent_run(body: AgentRunRequest, x_firsthand_user: str = Header(default=""), x_firsthand_role: str = Header(default="")):
    _require(_actor(x_firsthand_user, x_firsthand_role), {"crew"})
    ask_body = AskRequest(message=body.message, played_through_seconds=body.played_through_seconds)
    return await ask(ask_body, x_firsthand_user=x_firsthand_user, x_firsthand_role=x_firsthand_role)


@app.post("/api/workflow/witness")
def attach_witness(x_firsthand_user: str = Header(default=""), x_firsthand_role: str = Header(default="")):
    _require(_actor(x_firsthand_user, x_firsthand_role), {"crew"})
    return tools.attach_witness_report()


@app.post("/api/footage/transcribe")
def footage_transcribe(body: FootageTranscribeRequest, x_firsthand_user: str = Header(default=""), x_firsthand_role: str = Header(default="")):
    """Transcribe a window of bodycam audio into the incident record."""
    _require(_actor(x_firsthand_user, x_firsthand_role), {"crew"})
    kind = body.kind or "crew"
    return tools.transcribe_footage_window(
        clip=body.clip,
        start_seconds=body.start_seconds,
        end_seconds=body.end_seconds,
        noisy=body.noisy,
        kind=kind,
    )


@app.post("/api/footage/prewarm")
def footage_prewarm(body: ClipSelectRequest, x_firsthand_user: str = Header(default=""), x_firsthand_role: str = Header(default="")):
    _require(_actor(x_firsthand_user, x_firsthand_role), {"crew"})
    return tools.prewarm_clip_transcription(body.clip)


@app.get("/api/footage/audio")
def footage_audio(
    clip: str,
    start: float,
    end: float,
    user: str = "ravi",
    x_firsthand_user: str = Header(default=""),
    x_firsthand_role: str = Header(default=""),
):
    """Serve original audio for a footage window (♪ chip playback).

    <audio> cannot send custom headers, so `user` query is accepted as fallback.
    """
    try:
        actor = _actor(x_firsthand_user or user, x_firsthand_role)
    except CaseError:
        actor = scenario.user("ravi") or {"id": "ravi", "name": "Alex Rivera", "role": "crew"}
    path = scenario.clip_path(clip)
    if path is None:
        raise CaseError(404, "missing_clip", f"Clip {clip} is not on disk.")
    from .providers import stt as stt_provider

    wav = stt_provider.ensure_window_wav(path, float(start), float(end))
    if wav is None or not wav.exists():
        raise CaseError(500, "audio_extract_failed", "Could not extract audio window.")
    get_store().log_access(actor, f"audio:{clip}:{start}-{end}", True, "source_chip")
    return FileResponse(wav, media_type="audio/wav", filename=f"{Path(clip).stem}-{start}-{end}.wav")


# ------------------------------------------------------------------ handover / hospital / dispatch
@app.post("/api/destination")
def choose_destination(body: DestinationRequest, x_firsthand_user: str = Header(default=""), x_firsthand_role: str = Header(default="")):
    actor = _require(_actor(x_firsthand_user, x_firsthand_role), {"crew", "dispatch"})
    return get_store().choose_destination(body.facility_id, actor)


@app.post("/api/handover/prepare")
def prepare(body: PrepareRequest, x_firsthand_user: str = Header(default=""), x_firsthand_role: str = Header(default="")):
    actor = _require(_actor(x_firsthand_user, x_firsthand_role), {"crew"})
    return tools.responder_draft(body.eta_minutes, actor=actor, idempotency_key=body.idempotency_key, via=body.via)


@app.post("/api/handover/approve")
def approve(body: ApproveRequest, x_firsthand_user: str = Header(default=""), x_firsthand_role: str = Header(default="")):
    actor = _require(_actor(x_firsthand_user, x_firsthand_role), {"crew"})
    return tools.responder_approve(body.version, actor=actor, phrase=body.phrase, idempotency_key=body.idempotency_key, via=body.via)


@app.get("/api/hospital")
def hospital(x_firsthand_user: str = Header(default=""), x_firsthand_role: str = Header(default="")):
    actor = _require(_actor(x_firsthand_user, x_firsthand_role), {"hospital", "crew", "dispatch"})
    facility_id = actor.get("facility_id")
    if not facility_id:
        dest = get_store().get().get("destination")
        facility_id = dest["facility_id"] if dest else "vbgh"
    get_store().log_access(actor, f"hospital:{facility_id}", True, "hospital_view")
    return get_store().hospital_view(facility_id)


@app.post("/api/hospital/ack")
def acknowledge(body: AckRequest, x_firsthand_user: str = Header(default=""), x_firsthand_role: str = Header(default="")):
    actor = _require(_actor(x_firsthand_user, x_firsthand_role), {"hospital"})
    return get_store().acknowledge(body.alert_version, actor=actor, idempotency_key=body.idempotency_key)


@app.post("/api/hospital/bay")
def bay(body: BayRequest, x_firsthand_user: str = Header(default=""), x_firsthand_role: str = Header(default="")):
    actor = _require(_actor(x_firsthand_user, x_firsthand_role), {"hospital"})
    return get_store().mark_bay(body.status, actor=actor, note=body.note)


@app.post("/api/dispatch/followup/{followup_id}")
def followup(followup_id: str, body: FollowupRequest, x_firsthand_user: str = Header(default=""), x_firsthand_role: str = Header(default="")):
    actor = _require(_actor(x_firsthand_user, x_firsthand_role), {"dispatch"})
    return get_store().resolve_followup(followup_id, actor=actor, note=body.note)


@app.post("/api/clock/advance")
def advance_clock(body: ClockRequest, x_firsthand_user: str = Header(default=""), x_firsthand_role: str = Header(default="")):
    _require(_actor(x_firsthand_user, x_firsthand_role), {"crew", "dispatch"})
    return get_store().advance_clock(body.seconds)


# ------------------------------------------------------------------ frames / media helpers
@app.post("/api/frames")
def add_frame(body: FrameIn, x_firsthand_user: str = Header(default=""), x_firsthand_role: str = Header(default="")):
    _require(_actor(x_firsthand_user, x_firsthand_role), {"crew"})
    tools.remember_frame_b64(body.clip, body.timestamp_seconds, body.image_base64)
    return {"ok": True}


@app.get("/api/frame")
def frame(clip: str, t: float, x_firsthand_user: str = Header(default=""), x_firsthand_role: str = Header(default="")):
    actor = _actor(x_firsthand_user, x_firsthand_role) if (x_firsthand_user or x_firsthand_role) else None
    path = scenario.clip_path(clip)
    if path is None:
        raise CaseError(404, "not_found", "Unknown clip.")
    if actor and actor.get("role") == "hospital":
        # Only approved evidence frames
        view = get_store().hospital_view(actor.get("facility_id") or "")
        allowed = {e.get("source_clip") for e in view.get("evidence") or []}
        if clip not in allowed and allowed:
            get_store().log_access(actor, f"frame:{clip}", False, "not_approved")
            raise CaseError(403, "forbidden", "Clip not in approved evidence for your facility.")
        get_store().log_access(actor, f"frame:{clip}", True, "approved_evidence")
    from .vision import cached_frame
    return FileResponse(cached_frame(path, t), media_type="image/jpeg")


@app.get("/api/qa/summary")
def qa_summary(x_firsthand_user: str = Header(default=""), x_firsthand_role: str = Header(default="")):
    _require(_actor(x_firsthand_user, x_firsthand_role), {"crew", "dispatch"})
    state = get_store().get()
    return {
        "case_id": state["case_id"],
        "metrics": state["metrics"],
        "cost": summarize(state.get("costs") or []),
        "unit": state.get("unit"),
    }


@app.get("/api/events")
async def events(request: Request):
    store = get_store()
    last = store.revision

    async def gen():
        nonlocal last
        yield f"data: {json.dumps({'revision': last, 'type': 'hello'})}\n\n"
        while True:
            if await request.is_disconnected():
                break
            await asyncio.sleep(0.4)
            rev = store.revision
            if rev != last:
                last = rev
                yield f"data: {json.dumps({'revision': rev, 'type': 'case'})}\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream")


@app.post("/api/stt")
async def stt(file: UploadFile = File(...), x_firsthand_user: str = Header(default=""), x_firsthand_role: str = Header(default="")):
    _actor(x_firsthand_user, x_firsthand_role)
    from .providers import stt as stt_provider
    data = await file.read()
    tmp = config.CACHE_DIR / f"stt-{int(time.time()*1000)}.wav"
    config.CACHE_DIR.mkdir(parents=True, exist_ok=True)
    tmp.write_bytes(data)
    try:
        result = stt_provider.transcribe(tmp)
    finally:
        tmp.unlink(missing_ok=True)
    return result


@app.post("/api/unit/confirm-activation")
async def confirm_activation(body: FrameIn, x_firsthand_user: str = Header(default=""), x_firsthand_role: str = Header(default="")):
    """Cheap sensors already fired; confirm with a real vision check. Street-normal must fail."""
    _actor(x_firsthand_user, x_firsthand_role)
    store = get_store()
    clip = body.clip or store.get().get("clip")
    result = tools.confirm_emergency_scene(clip, body.timestamp_seconds, body.image_base64)
    if result.get("activate"):
        unit = store.activate_unit(
            reason=result.get("reason") or "Model-confirmed emergency response",
            confidence=float(result.get("confidence") or 0.8),
            pre_roll_retained=True,
        )
        store.set_unit_state("capturing", reason=unit.get("reason"))
        return {"ok": True, "activate": True, **result, "unit": store.get()["unit"]}
    unit = store.set_unit_state("standby", reason=result.get("reason") or "No emergency confirmed")
    return {"ok": True, "activate": False, **result, "unit": unit}


@app.post("/api/snapshots")
def add_snapshot(body: dict, x_firsthand_user: str = Header(default=""), x_firsthand_role: str = Header(default="")):
    _require(_actor(x_firsthand_user, x_firsthand_role), {"crew"})
    return tools.record_snapshot(body)


# ------------------------------------------------------------------ static
config.FRAMES_DIR.mkdir(parents=True, exist_ok=True)


# ------------------------------------------------------------------ live layer
@app.get("/api/live/track")
def live_track(clip: str):
    from . import live

    if scenario.clip_path(clip) is None:
        return {"frames": [], "observations": []}
    return live.build_track(clip)


@app.get("/api/live/speech")
def live_speech(clip: str):
    from . import live

    if scenario.clip_path(clip) is None:
        return {"lines": []}
    # Hear the footage's spoken commands ahead, so they answer in step with playback.
    for cue in scenario.clip_manifest_entry(clip).get("dialogue") or []:
        if cue["speaker"] == "medic":
            threading.Thread(target=live.hear, args=(clip, cue["t"], cue["end"]), daemon=True).start()
    return {"lines": live.speech(clip)}


@app.get("/api/live/facts")
def live_facts(clip: str):
    from . import live

    if scenario.clip_path(clip) is None:
        return {"facts": []}
    return {"facts": live.facts(clip)}


@app.post("/api/live/insight")
def live_insight(body: dict):
    from . import live

    lines = [str(x)[:300] for x in (body.get("lines") or [])][:60]
    try:
        return {"causes": live.insight(lines)}
    except Exception as exc:  # noqa: BLE001
        return {"causes": [], "error": exc.__class__.__name__}


@app.get("/api/live/hear")
def live_hear(clip: str, start: float, end: float):
    from . import live

    if scenario.clip_path(clip) is None:
        return {"text": ""}
    return {"text": live.hear(clip, start, end)}


@app.post("/api/live/command")
def live_command(body: dict, x_firsthand_user: str = Header(default=""), x_firsthand_role: str = Header(default="")):
    from . import live

    actor = _require(_actor(x_firsthand_user, x_firsthand_role), {"crew"})
    return live.command(str(body.get("text") or "")[:300], actor)


@app.get("/api/command")
def command_view(x_firsthand_user: str = Header(default=""), x_firsthand_role: str = Header(default="")):
    from . import command

    _require(_actor(x_firsthand_user, x_firsthand_role), {"crew", "dispatch"})
    return command.view()


@app.post("/api/command/{action}")
def command_action(action: str, body: dict, x_firsthand_user: str = Header(default=""), x_firsthand_role: str = Header(default="")):
    from . import command

    actor = _require(_actor(x_firsthand_user, x_firsthand_role), {"dispatch"})
    if action == "diversion":
        return command.set_diversion(str(body.get("facility_id") or ""), bool(body.get("on", True)), actor)
    if action == "reroute":
        return command.approve_reroute(actor)
    if action == "message":
        return command.message(str(body.get("text") or ""), actor)
    raise CaseError(404, "not_found", "Unknown action.")


@app.post("/api/gps")
def gps_report(body: dict):
    return gps.report(body)


@app.get("/api/gps")
def gps_latest():
    return gps.latest()


@app.get("/media/footage/{name}")
def media_footage(name: str):
    """Serve from the active incident's footage dir (supports live incident switch)."""
    safe = Path(name).name
    path = config.FOOTAGE_DIR / safe
    if not path.is_file():
        raise CaseError(404, "not_found", f"Missing footage {safe}")
    return FileResponse(path, media_type="video/mp4")


if config.AUDIO_DIR.exists():
    app.mount("/media/audio", StaticFiles(directory=str(config.AUDIO_DIR)), name="audio")
app.mount("/media/frames", StaticFiles(directory=str(config.FRAMES_DIR)), name="frames")
# Keep legacy /media for any leftover posters under media/
if config.MEDIA_DIR.exists():
    app.mount("/media/legacy", StaticFiles(directory=str(config.MEDIA_DIR)), name="media-legacy")

DIST = config.FRONTEND_DIST
if DIST.exists():
    assets = DIST / "assets"
    if assets.exists():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    @app.get("/")
    def spa_root():
        return FileResponse(DIST / "index.html")

    @app.get("/{full_path:path}")
    def spa_fallback(full_path: str):
        candidate = DIST / full_path
        if candidate.is_file():
            return FileResponse(candidate)
        if full_path.startswith(("api/", "media/")):
            raise CaseError(404, "not_found", "Missing.")
        return FileResponse(DIST / "index.html")
else:

    @app.get("/")
    def legacy_root():
        return JSONResponse({"ok": True, "message": "Build the frontend: cd frontend && npm run build"})


def main() -> None:
    import uvicorn
    uvicorn.run("server.main:app", host=config.HOST, port=config.PORT, reload=False)


if __name__ == "__main__":
    main()
