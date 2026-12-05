import os
os.environ.setdefault("LION_OWNER_ACCESS_KEY", "test-owner-key")

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app, headers={"X-LION-OWNER-KEY": "test-owner-key"})


def test_observer_source_catalog_distinguishes_candidates_from_connected():
    response = client.get("/api/v1/observer/sources")
    assert response.status_code == 200
    body = response.json()
    assert any(x["id"] == "espn_public" and x["status"] == "ADAPTER_IMPLEMENTED" for x in body["sources"])
    assert any(x["id"] == "rolling_insights_datafeeds" and x["status"] == "AWAITING_ACCOUNT_TOKEN" for x in body["sources"])


def test_shilang_schema_exposes_versioned_contract_and_no_autonomous_execution():
    response = client.get("/api/v1/shilang/schema")
    assert response.status_code == 200
    body = response.json()
    assert body["version"] == "1.1.0"
    assert "correlation_id" in body["required_controls"]
    assert body["autonomous_execution"] is False


def test_shilang_requires_payload_hash():
    payload = {
        "correlation_id": "corr-1",
        "trace_id": "trace-1",
        "sender": "LIVE_OBSERVER",
        "recipient": "BAI",
        "message_type": "OBSERVATION",
        "created_at": "2026-12-04T19:00:00-08:00",
        "payload": {"event_id": "evt-1", "score": {"home": 7, "away": 3}},
    }
    response = client.post("/api/v1/shilang/validate", json=payload)
    assert response.status_code == 200
    assert response.json()["status"] == "PAYLOAD_HASH_REQUIRED"
    assert response.json()["execution_authorized"] is False
