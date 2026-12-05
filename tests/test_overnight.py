"""Overnight acceptance: sheet rules, metrics, STT window cache keys, hospital heading."""

from pathlib import Path

from fastapi.testclient import TestClient

from server import config
from server.main import app
from server.providers import stt as stt_provider
from server.store import get_store, reset_singleton


CREW = {"id": "ravi", "name": "Alex Rivera", "role": "crew"}


def setup_function():
    reset_singleton()
    get_store().reset()


def _headers(user="ravi"):
    return {"X-Firsthand-User": user}


def test_destination_keeps_short_name():
    store = get_store()
    dest = store.choose_destination("vbgh", CREW)
    assert dest.get("short")
    view = store.public_view()
    assert view["destination"]["short"]
    assert "VB" in view["destination"]["short"] or "General" in view["destination"]["name"]


def test_manual_actions_and_metrics_enrichment():
    store = get_store()
    store.choose_destination("vbgh", CREW)
    store.prepare(12, actor=CREW, via="manual")
    store.approve(1, actor=CREW, via="manual")
    m = store.public_view()["metrics"]
    assert m["manual_actions"] >= 2
    assert m["manual_interactions"] == m["manual_actions"]
    assert m.get("first_publish_at")


def test_unknown_does_not_overwrite_known_on_sheet():
    store = get_store()
    store.add_evidence({
        "kind": "visual",
        "label": "Monitor · SpO2",
        "status": "approved",
        "fields": {"SpO2": {"value": "94"}},
        "observation": "SpO2 94",
        "unknown": False,
        "source_timestamp_seconds": 38,
        "source": {"type": "frame", "start": 38},
    })
    # Force approved status
    eid = store.get()["evidence"][-1]["id"]
    store.review_evidence(eid, "approved", CREW)
    store.add_snapshot({
        "reason": "monitor_read",
        "source_timestamp_seconds": 42,
        "fields": {"SpO2": {"value": "Unknown"}},
        "thumbnail_url": None,
    })
    sheet = store.build_handover_sheet(store.get())
    findings = next((s for s in sheet["sections"] if s["id"] == "findings"), None)
    assert findings
    spo2_lines = [ln for ln in findings["lines"] if "spo2" in (ln.get("label") or "").lower() or "spo2" in (ln.get("id") or "").lower()]
    # If a SpO2 slot exists, it must not be Unknown after a known value
    for ln in spo2_lines:
        assert not (ln.get("unknown") and "94" not in str(ln.get("text"))), ln


def test_window_cache_key_stable():
    p = Path(__file__).resolve()
    a = stt_provider.window_cache_key(p, 5.0, 18.0, prompt="x", language="en")
    b = stt_provider.window_cache_key(p, 5.0, 18.0, prompt="x", language="en")
    c = stt_provider.window_cache_key(p, 5.0, 18.0, prompt="y", language="en")
    assert a == b
    assert a != c


def test_ask_reply_and_search_memory():
    client = TestClient(app)
    client.post("/api/case/reset", headers=_headers())
    res = client.post(
        "/api/ask",
        json={"message": "Search earlier scenes and patient history for last contact"},
        headers=_headers(),
    )
    assert res.status_code == 200
    body = res.json()
    assert body.get("reply")
    assert "case" in body


def test_hospital_heading_never_blank():
    client = TestClient(app)
    case = client.get("/api/case", headers=_headers()).json()
    # Even without destination chosen, sheet destination may be None — UI uses fallback.
    # After choose, short must be present.
    client.post("/api/destination", json={"facility_id": "vbgh"}, headers=_headers())
    case = client.get("/api/case", headers=_headers()).json()
    assert case["destination"]["short"]
    assert case["sheet"]["destination"]["short"]


def test_ruko_interrupt_drafts_eta_5():
    client = TestClient(app)
    client.post("/api/destination", json={"facility_id": "vbgh"}, headers=_headers())
    res = client.post(
        "/api/ask",
        json={"message": "Ruko, ab paanch minute"},
        headers=_headers(),
    )
    assert res.status_code == 200
    body = res.json()
    assert body["ok"] is True
    prepared = next((v for v in body["case"]["versions"] if v["status"] == "prepared"), None)
    assert prepared is not None
    assert prepared["eta_minutes"] == 5


def test_street_normal_confirm_blocked():
    from server import tools

    out = tools.confirm_emergency_scene("street-normal.mp4", 2.0, "")
    assert out["activate"] is False
