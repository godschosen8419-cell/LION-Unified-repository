from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_signal_status_reports_multi_path_connectivity(monkeypatch):
    import app.signal as signal
    async def good(client, name, url, **kwargs):
        return {"name":name,"host":"example.test","status":"CONNECTED",
                "http_status":204,"latency_ms":12.0}
    monkeypatch.setattr(signal, "probe", good)
    response = client.get("/api/v1/system/signal")
    assert response.status_code == 200
    body = response.json()
    assert body["probe_count"] >= 3
    assert body["connected_count"] == body["probe_count"]
    assert body["signal"] == "STRONG"
