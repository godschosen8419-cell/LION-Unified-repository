from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_weather_ensemble_requires_coordinates():
    assert client.get("/api/v1/weather/ensemble").status_code == 422

def test_weather_ensemble_shows_degraded_when_all_sources_fail(monkeypatch):
    import app.weather as weather
    async def fail(*args, **kwargs):
        return weather.failed("test_source", "UPSTREAM_ERROR")
    monkeypatch.setattr(weather, "weather_company", fail)
    monkeypatch.setattr(weather, "noaa", fail)
    monkeypatch.setattr(weather, "open_meteo", fail)
    monkeypatch.setattr(weather, "met_norway", fail)
    monkeypatch.setattr(weather, "get_shared_client", lambda: object())
    r = client.get("/api/v1/weather/ensemble?latitude=36.1699&longitude=-115.1398")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "DEGRADED"
    assert body["is_live"] is False
    assert body["connected_count"] == 0
