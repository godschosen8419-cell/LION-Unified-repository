import os
os.environ.setdefault("LION_OWNER_ACCESS_KEY", "test-owner-key")

from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app, headers={"X-LION-OWNER-KEY": "test-owner-key"})

def owner_headers(monkeypatch):
    monkeypatch.setenv("LION_OWNER_ACCESS_KEY", "test-owner-key")
    return {"X-LION-OWNER-KEY": "test-owner-key"}

def test_root_serves_private_command_center_shell() -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert "Private Command Center" in response.text
    assert "/assets/command-center.js" in response.text

def test_health_endpoint() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "bergan"}

def test_protected_api_rejects_missing_owner_key(monkeypatch) -> None:
    monkeypatch.setenv("LION_OWNER_ACCESS_KEY", "test-owner-key")
    response = client.get("/api/v1/system/status", headers={"X-LION-OWNER-KEY": ""})
    assert response.status_code == 401

def test_module_registry_preserves_lion_engines(monkeypatch) -> None:
    headers = owner_headers(monkeypatch)
    response = client.get("/api/v1/system/modules", headers=headers)
    assert response.status_code == 200
    module_ids = {module["id"] for module in response.json()["modules"]}
    assert {"BERGAN", "BAI", "AIOE", "AIDRA", "EIB", "SHI-LANG"} <= module_ids

def test_status_does_not_expose_credentials(monkeypatch) -> None:
    headers = owner_headers(monkeypatch)
    response = client.get("/api/v1/system/status", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert not ({"odds_api_key", "sports_data_api_key", "weather_api_key"} & set(body))
