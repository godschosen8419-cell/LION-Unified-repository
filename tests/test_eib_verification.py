import os
os.environ.setdefault("LION_OWNER_ACCESS_KEY", "test-owner-key")

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.eib_verification import EvidenceAssessmentRequest, SourceObservation, assess_evidence, sign_source_observation
from app.main import app

client = TestClient(app, headers={"X-LION-OWNER-KEY": "test-owner-key"})


def observation(provider: str, *, identity: bool = True, host: str | None = None):
    return SourceObservation(
        provider_id=provider,
        source_url=f"https://{host or provider + '.example'}/feed",
        observed_at=datetime.now(timezone.utc).isoformat(),
        http_status=200,
        authenticated=identity,
        provider_identity_confirmed=identity,
        payload_hash="sha256:fixture",
        claims={"score": "3-2", "event_id": "fixture-1"},
    )


def test_connected_single_provider_is_provisional_not_verified():
    result = assess_evidence(EvidenceAssessmentRequest(
        subject="test score",
        observations=[observation("provider-a")],
    ))
    assert result["status"] == "PROVISIONAL"
    assert result["data_use"] == "RESTRICTED_ANALYSIS_ONLY"
    assert result["recommendation_authorized"] is False


def test_two_independent_attested_providers_can_reach_verified_tier(monkeypatch):
    monkeypatch.setenv("EIB_ATTESTATION_SECRET", "test-secret-that-is-at-least-32-characters")
    sources = [observation("provider-a"), observation("provider-b")]
    for source in sources:
        source.attestation_signature = sign_source_observation(source)
    result = assess_evidence(EvidenceAssessmentRequest(
        subject="test score",
        observations=sources,
    ))
    assert result["status"] == "VERIFIED"
    assert result["data_use"] == "TRUSTED_DATA_PIPELINE"



def test_client_assertions_cannot_self_certify_provider_identity():
    result = assess_evidence(EvidenceAssessmentRequest(
        subject="test score",
        observations=[observation("provider-a"), observation("provider-b")],
    ))
    assert result["status"] == "CORROBORATED"
    assert result["identity_confirmed_provider_count"] == 0

def test_shared_upstream_does_not_count_as_independent():
    a = observation("mirror-a")
    b = observation("mirror-b")
    a.independence_group = "same-upstream"
    b.independence_group = "same-upstream"
    result = assess_evidence(EvidenceAssessmentRequest(subject="test", observations=[a, b]))
    assert result["status"] == "PROVISIONAL"


def test_stale_observations_remain_investigable_but_not_trusted():
    old = observation("provider-a")
    old.observed_at = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    result = assess_evidence(EvidenceAssessmentRequest(subject="test", observations=[old]))
    assert result["status"] == "UNVERIFIED"
    assert "Refresh stale or invalidly timestamped observations." in result["verification_gaps"]


def test_conflicts_are_quarantined_not_silently_resolved():
    result = assess_evidence(EvidenceAssessmentRequest(
        subject="conflicting score",
        observations=[observation("provider-a"), observation("provider-b")],
        known_conflict=True,
    ))
    assert result["status"] == "CONFLICTING"
    assert result["data_use"] == "QUARANTINE_CONFLICT_REVIEW"


def test_eib_routes_expose_policy_and_assessment():
    assert client.get("/api/v1/eib/status").status_code == 200
    response = client.post("/api/v1/eib/assess", json={
        "subject": "fixture",
        "observations": [{
            "provider_id": "a",
            "source_url": "https://a.example/feed",
            "observed_at": datetime.now(timezone.utc).isoformat(),
            "http_status": 200,
            "authenticated": True,
            "claims": {"score": "3-2"}
        }]
    })
    assert response.status_code == 200
    assert response.json()["status"] == "PROVISIONAL"

def test_disagreeing_claims_are_automatically_conflicting():
    a = observation("provider-a")
    b = observation("provider-b")
    b.claims = {"score": "4-2", "event_id": "fixture-1"}
    result = assess_evidence(EvidenceAssessmentRequest(subject="test", observations=[a, b]))
    assert result["status"] == "CONFLICTING"
    assert result["distinct_claim_fingerprints"] == 2
