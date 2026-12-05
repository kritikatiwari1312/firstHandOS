from fastapi.testclient import TestClient

from server.main import app


def test_sign_in_gate(monkeypatch):
    monkeypatch.setenv("DEMO_PASSWORD", "pw-for-test")
    client = TestClient(app)
    assert client.get("/api/health").status_code == 401
    assert client.post("/api/auth/password", json={"username": "demo", "password": "no"}).status_code == 401
    assert client.post("/api/auth/password", json={"username": "demo", "password": "pw-for-test"}).json()["demo"]
    assert client.get("/api/health").status_code == 200
    client.post("/api/auth/logout")
    assert client.get("/api/health").status_code == 401
