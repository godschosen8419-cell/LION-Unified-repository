from datetime import datetime, timezone

from app.eib_verification import verify_evidence

NOW = datetime(2026, 12, 4, 20, 0, tzinfo=timezone.utc)
PAYLOAD = {"event_id": "evt-1", "home_score": 21}


def evidence(source_id, url, facts=None):
    return {
        "source_id": source_id,
        "url": url,
        "http_status": 200,
        "authenticated": source_id not in {"the_odds_api", "sportsdataio", "google_gemini"},
        "retrieved_at": "2026-12-04T19:59:00Z",
        "payload": PAYLOAD,
        "record_count": 1,
        "declared_count": 1,
        "facts": facts or [],
    }


def score_fact():
    return [{"key": "evt-1:home_score", "path": "home_score", "value": 21}]


def test_critical_data_requires_independent_corroboration():
    result = verify_evidence({
        "data_type": "live_score",
        "evidence": [evidence("espn", "https://site.api.espn.com/scoreboard", score_fact())],
    }, NOW)
    assert result["status"] == "REVIEW_REQUIRED"
    assert not result["verified"]


def test_independent_sources_can_verify_matching_payload_fact():
    result = verify_evidence({
        "data_type": "live_score",
        "evidence": [
            evidence("espn", "https://site.api.espn.com/scoreboard", score_fact()),
            evidence("sportsdataio", "https://api.sportsdata.io/v3/nfl/scores/json", score_fact()),
        ],
    }, NOW)
    assert result["status"] == "VERIFIED"
    assert result["verified"]


def test_credentialed_provider_requires_explicit_authentication_evidence():
    item = evidence("sportsdataio", "https://api.sportsdata.io/v3/nfl/scores/json")
    item["authenticated"] = False
    result = verify_evidence({"data_type": "general", "evidence": [item]}, NOW)
    assert result["checks"][0]["status"] == "AUTHENTICATION_NOT_PROVEN"
    assert not result["verified"]


def test_untrusted_domain_is_rejected():
    result = verify_evidence({
        "data_type": "general",
        "evidence": [evidence("espn", "https://fake.example.com/scoreboard")],
    }, NOW)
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


def test_fact_must_match_raw_payload():
    item = evidence("espn", "https://site.api.espn.com/scoreboard", [
        {"key": "evt-1:home_score", "path": "home_score", "value": 99}
    ])
    result = verify_evidence({"data_type": "general", "evidence": [item]}, NOW)
    assert result["checks"][0]["status"] == "FACT_VALUE_MISMATCH"
    assert not result["verified"]
