from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_sportsapi_status_does_not_expose_secret(monkeypatch):
    monkeypatch.delenv("SPORTSAPI_API_KEY", raising=False)
    response = client.get("/api/v1/sportsapi/status")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "MISSING_CREDENTIALS"
    assert body["credential_env"] == "SPORTSAPI_API_KEY"
    assert "key" not in body


def test_sportsapi_requires_server_key(monkeypatch):
    monkeypatch.delenv("SPORTSAPI_API_KEY", raising=False)
    response = client.get("/api/v1/sportsapi/sports")
    assert response.status_code == 503
    assert response.json()["detail"]["required_environment_variable"] == "SPORTSAPI_API_KEY"


def test_sportsapi_livescores_rejects_invalid_sport():
    response = client.get("/api/v1/sportsapi/livescores?sport=football%2F..%2Fadmin")
    assert response.status_code == 422
