from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app, headers={"X-LION-OWNER-KEY": "test-owner-access-key-32-chars-minimum"})

def test_root_endpoint() -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["gateway"] == "BERGAN"

def test_health_endpoint() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "bergan"}

def test_module_registry_preserves_lion_engines() -> None:
    response = client.get("/api/v1/system/modules")
    assert response.status_code == 200
    module_ids = {module["id"] for module in response.json()["modules"]}
    assert {"BERGAN", "BAI", "AIOE", "AIDRA", "EIB", "SHI-LANG"} <= module_ids

def test_status_does_not_expose_credentials() -> None:
    response = client.get("/api/v1/system/status")
    assert response.status_code == 200
    body = response.json()
    assert not ({"odds_api_key", "sports_data_api_key", "weather_api_key"} & set(body))
