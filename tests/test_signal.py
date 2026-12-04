import asyncio
import httpx
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_signal_status_reports_multi_path_connectivity(monkeypatch):
    import app.main as main
    async def good(client, name, url, **kwargs):
        return {"name":name,"host":"example.test","status":"CONNECTED",
                "http_status":204,"latency_ms":12.0}
    monkeypatch.setattr(main.signal_engine, "probe", good)
    monkeypatch.setattr(main, "get_shared_client", lambda: object())
    response = client.get("/api/v1/system/signal")
    assert response.status_code == 200
    body = response.json()
    assert body["probe_count"] >= 3
    assert body["connected_count"] == body["probe_count"]
    assert body["signal"] == "STRONG"

def test_signal_engine_retries_transient_get_status():
    from app.signal import signal_request
    calls = {"count":0}
    def handler(request):
        calls["count"] += 1
        return httpx.Response(503 if calls["count"] == 1 else 200, request=request)
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as session:
            response = await signal_request(session,"GET","https://signal-test.example/health")
            assert response.status_code == 200
    asyncio.run(run())
    assert calls["count"] == 2
