import os
os.environ.setdefault("LION_OWNER_ACCESS_KEY", "test-owner-key")

from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app, headers={"X-LION-OWNER-KEY": "test-owner-key"})

def test_unified_pipeline_graph_exposes_agent_nodes():
    response = client.get("/api/v1/intelligence/pipeline/graph")
    assert response.status_code == 200
    body = response.json()
    node_ids = {node["id"] for node in body["nodes"]}
    assert {"BERGAN", "INGEST", "EVIDENCE", "BAI", "AIOE", "AIDRA", "EIB", "SHI-LANG", "OUTPUT"} <= node_ids

def test_unified_pipeline_status_is_honest_about_storage():
    response = client.get("/api/v1/intelligence/pipeline/status")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "PARTIALLY_INTEGRATED"
    assert body["persistent_storage"] in {"CONFIGURED", "NOT_CONFIGURED"}

def test_unified_pipeline_never_invents_a_pick():
    payload = {
        "sport": "basketball",
        "event_id": "test-event",
        "team_stats": {"points_per_game": 110.0},
        "opponent_stats": {"points_per_game": 105.0},
        "odds_decimal": 1.9,
        "context": {}
    }
    response = client.post("/api/v1/intelligence/pipeline/analyze", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert body["governance"]["recommendation_authorized"] is False
    assert body["analysis"]["overall_verdict"] == "NO_VERIFIED_PICK_IN_THIS_ANALYSIS"
    assert len(body["agent_messages"]) >= 4


def test_unified_pipeline_allows_restricted_analysis_for_provisional_source():
    from datetime import datetime, timezone
    payload = {
        "sport": "basketball",
        "event_id": "provisional-event",
        "team_stats": {"points_per_game": 110.0},
        "opponent_stats": {"points_per_game": 105.0},
        "context": {
            "source_observations": [{
                "provider_id": "single-feed",
                "source_url": "https://scores.example/feed",
                "observed_at": datetime.now(timezone.utc).isoformat(),
                "http_status": 200,
                "authenticated": True,
                "claims": {"score": "3-2", "event_id": "provisional-event"},
            }]
        },
    }
    response = client.post("/api/v1/intelligence/pipeline/analyze", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert body["governance"]["evidence_tier"] == "PROVISIONAL"
    assert body["governance"]["restricted_analysis_allowed"] is True
    assert body["governance"]["recommendation_authorized"] is False
    assert body["status"] == "RESTRICTED_ANALYSIS_AVAILABLE_RELEASE_BLOCKED"



def test_pipeline_emits_shilang_v11_integrity_envelopes():
    payload = {
        "sport": "basketball",
        "event_id": "shilang-envelope-test",
        "team_stats": {"points_per_game": 110.0},
        "opponent_stats": {"points_per_game": 105.0},
        "context": {}
    }
    response = client.post("/api/v1/intelligence/pipeline/analyze", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert body["agent_messages"]
    for message in body["agent_messages"]:
        assert message["protocol_version"] == "1.1.0"
        assert message["correlation_id"] == body["trace_id"]
        assert message["message_type"] == "FINDING"
        assert len(message["payload_sha256"]) == 64
