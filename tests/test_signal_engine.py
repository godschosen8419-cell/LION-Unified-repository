import os
os.environ.setdefault("LION_OWNER_ACCESS_KEY", "test-owner-key")

import asyncio
import httpx
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app, headers={"X-LION-OWNER-KEY": "test-owner-key"})

def test_signal_endpoint_reports_independent_paths(monkeypatch):
    import app.main as main
    async def connected(client, name, url, **kwargs):
        return {"name":name,"host":"example.test","status":"CONNECTED",
                "http_status":200,"latency_ms":10.0}
    monkeypatch.setattr(main.signal_engine, "probe", connected)
    monkeypatch.setattr(main, "get_shared_client", lambda: object())
    response = client.get("/api/v1/system/signal")
    assert response.status_code == 200
    body = response.json()
    assert body["signal"] == "STRONG"
    assert body["connected_count"] == body["probe_count"]

def test_provider_health_uses_active_probes(monkeypatch):
    import app.routes as routes
    async def connected(client, name, url, **kwargs):
        return {"name":name,"host":"provider.test","status":"CONNECTED",
                "http_status":200,"latency_ms":12.0}
    monkeypatch.setattr(routes, "probe", connected)
    monkeypatch.setattr(routes, "get_shared_client", lambda: object())
    response = client.get("/api/v1/providers/health")
    assert response.status_code == 200
    body = response.json()
    assert body["connected_count"] >= 4
    assert body["provider_count"] == len(body["providers"])

def test_signal_engine_retries_transient_get_status():
    from app.signal import signal_request
    calls = {"count":0}
    def handler(request):
        calls["count"] += 1
        return httpx.Response(503 if calls["count"] == 1 else 200, request=request)
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as session:
            response = await signal_request(session, "GET", "https://signal-test.example/health")
            assert response.status_code == 200
    asyncio.run(run())
    assert calls["count"] == 2
