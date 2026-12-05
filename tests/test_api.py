from fastapi.testclient import TestClient

from server.main import app
from server.store import get_store, reset_singleton


def setup_function():
    reset_singleton()
    get_store().reset()


def _headers(user="ravi"):
    return {"X-Firsthand-User": user}


def test_health_and_scenario():
    client = TestClient(app)
    h = client.get("/api/health")
    assert h.status_code == 200
    assert h.json()["ok"] is True
    s = client.get("/api/scenario")
    assert s.status_code == 200
    body = s.json()
    names = [c["name"] for c in body["clips"]]
    assert "final.mp4" in names
    assert "street-normal.mp4" in names
    assert "veo-test-arrival.mp4" not in names
    # Stale media/footage/final-* copies must not be the source of truth
    assert not any(n.startswith("final-") for n in names)


def test_ask_scene_proposes_evidence():
    client = TestClient(app)
    client.post("/api/clip", json={"clip": "final.mp4"}, headers=_headers())
    res = client.post(
        "/api/ask",
        json={"message": "What do you see on the bodycam? Show the source frame."},
        headers=_headers(),
    )
    assert res.status_code == 200
    body = res.json()
    assert body["ok"] is True
    evidence = body["case"]["evidence"]
    assert evidence
    assert evidence[-1]["status"] == "proposed"


def test_approve_evidence_via_voice_not_draft():
    client = TestClient(app)
    client.post("/api/clip", json={"clip": "final.mp4"}, headers=_headers())
    client.post(
        "/api/ask",
        json={"message": "What do you see on the bodycam? Show the source frame."},
        headers=_headers(),
    )
    res = client.post(
        "/api/ask",
        json={"message": "Yes, that looks right. Approve this evidence."},
        headers=_headers(),
    )
    assert res.status_code == 200
    body = res.json()
    assert body["ok"] is True
    assert "No prepared draft" not in (body.get("reply") or "")
    assert any(e["status"] == "approved" for e in body["case"]["evidence"])


def test_handover_eta_revision_and_hospital_ack():
    client = TestClient(app)
    client.post("/api/destination", json={"facility_id": "vbgh"}, headers=_headers())
    client.post(
        "/api/evidence",
        json={"kind": "visual", "label": "Scene", "value": "patient care visible", "observation": "EMS scene visible"},
        headers=_headers(),
    )
    # approve evidence
    case = client.get("/api/case", headers=_headers()).json()
    eid = case["evidence"][0]["id"]
    client.post(f"/api/evidence/{eid}/review", json={"decision": "approved"}, headers=_headers())

    prep = client.post("/api/handover/prepare", json={"eta_minutes": 12}, headers=_headers())
    assert prep.status_code == 200
    v1 = prep.json()["version"]
    client.post("/api/handover/approve", json={"version": v1, "phrase": "send"}, headers=_headers())

    prep2 = client.post("/api/handover/prepare", json={"eta_minutes": 5}, headers=_headers())
    v2 = prep2.json()["version"]
    client.post("/api/handover/approve", json={"version": v2}, headers=_headers())

    late = client.post("/api/hospital/ack", json={"alert_version": v1}, headers=_headers("priya"))
    assert late.status_code == 200
    assert late.json()["accepted"] is False

    ok = client.post("/api/hospital/ack", json={"alert_version": v2}, headers=_headers("priya"))
    assert ok.json()["accepted"] is True

    bay = client.post("/api/hospital/bay", json={"status": "ready"}, headers=_headers("priya"))
    assert bay.status_code == 200
    assert bay.json()["status"] == "ready"


def test_unit_activate():
    client = TestClient(app)
    res = client.post(
        "/api/unit/activate",
        json={"reason": "siren + motion", "confidence": 0.9},
        headers=_headers(),
    )
    assert res.status_code == 200
    assert res.json()["unit"]["state"] == "activated"
