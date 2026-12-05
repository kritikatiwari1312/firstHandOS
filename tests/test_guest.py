from fastapi.testclient import TestClient

from server.main import app


def test_guests_get_separate_cases(monkeypatch):
    monkeypatch.setenv("GUEST_ACCESS", "1")
    with TestClient(app) as one, TestClient(app) as two:
        assert one.get("/api/case").status_code == 401
        assert one.post("/api/auth/guest").status_code == 200
        assert two.post("/api/auth/guest").status_code == 200
        head = {"x-firsthand-user": "ravi"}
        mine = one.post("/api/case/reset", headers=head).json()["session"]
        theirs = two.post("/api/case/reset", headers=head).json()["session"]
        one.post("/api/clip", json={"clip": "street-normal.mp4"}, headers=head)
        assert mine != theirs
        assert two.get("/api/case", headers=head).json()["clip"] != "street-normal.mp4"
        assert one.get("/api/case", headers=head).json()["clip"] == "street-normal.mp4"
