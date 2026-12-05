from fastapi.testclient import TestClient

from server.main import app


def test_guests_cannot_upload(monkeypatch):
    monkeypatch.setenv("GUEST_ACCESS", "1")
    with TestClient(app) as client:
        client.post("/api/auth/guest")
        res = client.post("/api/upload", files={"file": ("a.mp4", b"x")})
        assert res.status_code == 403
