from datetime import datetime, timezone
from app.eib_verification import verify_evidence

NOW = datetime(2026, 12, 4, 20, 0, tzinfo=timezone.utc)
PAYLOAD = {"event_id": "evt-1", "home_score": 21}

def evidence(source_id, url, facts=None):
    return {
        "source_id": source_id, "url": url, "http_status": 200,
        "retrieved_at": "2026-12-04T19:59:00Z", "payload": PAYLOAD,
        "record_count": 1, "declared_count": 1, "facts": facts or [],
    }

def test_critical_data_requires_independent_corroboration():
    request = {"data_type": "live_score", "evidence": [
        evidence("espn", "https://site.api.espn.com/scoreboard",
                 [{"key": "evt-1:home_score", "path": "home_score", "value": 21}])
    ]}
    result = verify_evidence(request, NOW)
    assert result["status"] == "REVIEW_REQUIRED"
    assert not result["verified"]

def test_independent_sources_can_verify_matching_fact():
    request = {"data_type": "live_score", "evidence": [
        evidence("espn", "https://site.api.espn.com/scoreboard",
                 [{"key": "evt-1:home_score", "path": "home_score", "value": 21}]),
        evidence("sportsdataio", "https://api.sportsdata.io/v3/nfl/scores/json",
                 [{"key": "evt-1:home_score", "path": "home_score", "value": 21}]),
    ]}
    result = verify_evidence(request, NOW)
    assert result["status"] == "VERIFIED"
    assert result["verified"]

def test_untrusted_domain_is_rejected():
    request = {"data_type": "general", "evidence": [
        evidence("espn", "https://fake.example.com/scoreboard")
    ]}
    result = verify_evidence(request, NOW)
    assert result["checks"][0]["status"] == "SOURCE_URL_MISMATCH"
    assert not result["verified"]

def test_stale_data_is_rejected():
    item = evidence("open_meteo", "https://api.open-meteo.com/v1/forecast")
    item["retrieved_at"] = "2026-12-03T19:00:00Z"
    result = verify_evidence({"data_type": "weather", "evidence": [item]}, NOW)
    assert result["checks"][0]["status"] == "STALE_DATA"
    assert not result["verified"]

def test_truncated_data_is_rejected():
    item = evidence("espn", "https://site.api.espn.com/scoreboard")
    item["declared_count"] = 20
    item["record_count"] = 5
    result = verify_evidence({"data_type": "general", "evidence": [item]}, NOW)
    assert result["checks"][0]["status"] == "INCOMPLETE_DATA"
    assert not result["verified"]
