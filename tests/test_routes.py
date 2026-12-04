from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_provider_health_reports_active_provider_signals(monkeypatch):
    import app.routes as routes
    async def good(client, name, url, **kwargs):
        return {"name":name,"host":"provider.test","status":"CONNECTED",
                "http_status":200,"latency_ms":15.0}
    monkeypatch.setattr(routes, "probe", good)
    monkeypatch.setattr(routes, "get_shared_client", lambda: object())
    response = client.get("/api/v1/providers/health")
    assert response.status_code == 200
    body = response.json()
    assert "providers" in body
    assert all("status" in item for item in body["providers"])
    assert body["connected_count"] >= 4
    assert body["provider_count"] == len(body["providers"])

def test_market_events_without_key_never_claim_live(monkeypatch):
    monkeypatch.delenv("ODDS_API_KEY", raising=False)
    response = client.get("/api/v1/market/events")
    assert response.status_code == 200
    assert response.json()["status"] == "MISSING_CREDENTIALS"
    assert response.json()["is_live"] is False
    assert response.json()["events"] == []

def test_weather_requires_coordinates():
    assert client.get("/api/v1/weather/current").status_code == 422

def test_bergan_evaluate_does_not_fabricate_predictions():
    response = client.post("/api/v1/bergan/evaluate", json={"input": "test"})
    assert response.status_code == 200
    assert response.json()["prediction"] is None
