"""EIB adaptive evidence assessment.

This module separates source connectivity from evidence trust. It classifies
observations and recommends verification work; it never manufactures evidence,
authenticates a provider by assertion, or self-approves consequential output.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
from typing import Any
from urllib.parse import urlparse

from fastapi import APIRouter
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/v1/eib", tags=["eib-adaptive-verification"])

EIB_POLICY_VERSION = "2.0.0"
LIVE_FRESHNESS_SECONDS = 180


class SourceObservation(BaseModel):
    provider_id: str = Field(min_length=1, max_length=120)
    provider_name: str | None = None
    source_url: str = Field(min_length=8, max_length=2048)
    observed_at: str
    http_status: int | None = Field(default=None, ge=100, le=599)
    authenticated: bool | None = None
    provider_identity_confirmed: bool = False  # diagnostic hint only; never trusted directly
    payload_hash: str | None = None
    attestation_signature: str | None = None
    independence_group: str | None = None
    claims: dict[str, Any] = Field(default_factory=dict)


class EvidenceAssessmentRequest(BaseModel):
    subject: str = Field(min_length=1, max_length=300)
    observations: list[SourceObservation] = Field(default_factory=list, max_length=100)
    expected_freshness_seconds: int = Field(default=LIVE_FRESHNESS_SECONDS, ge=1, le=604800)
    known_conflict: bool = False
    context: dict[str, Any] = Field(default_factory=dict)


def _parse_time(value: str) -> datetime | None:
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            return None
        return stamp.astimezone(timezone.utc)
    except (TypeError, ValueError):
        return None


def _attestation_message(source: SourceObservation) -> bytes:
    body = {
        "provider_id": source.provider_id,
        "source_url": source.source_url,
        "observed_at": source.observed_at,
        "http_status": source.http_status,
        "payload_hash": source.payload_hash,
        "independence_group": source.independence_group or source.provider_id,
        "claims": source.claims,
    }
    return json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")


def sign_source_observation(source: SourceObservation) -> str:
    """Internal adapter helper; never expose this operation as a public route."""
    secret = os.getenv("EIB_ATTESTATION_SECRET", "").encode("utf-8")
    if len(secret) < 32:
        raise RuntimeError("EIB_ATTESTATION_SECRET must contain at least 32 characters.")
    if not source.payload_hash:
        raise ValueError("A payload hash is required before an observation can be attested.")
    return hmac.new(secret, _attestation_message(source), hashlib.sha256).hexdigest()


def _attestation_valid(source: SourceObservation) -> bool:
    secret = os.getenv("EIB_ATTESTATION_SECRET", "").encode("utf-8")
    if len(secret) < 32 or not source.attestation_signature or not source.payload_hash:
        return False
    expected = hmac.new(secret, _attestation_message(source), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, source.attestation_signature)


def _source_check(source: SourceObservation, now: datetime, freshness: int) -> dict[str, Any]:
    parsed = urlparse(source.source_url)
    https = parsed.scheme == "https" and bool(parsed.hostname)
    stamp = _parse_time(source.observed_at)
    age = (now - stamp).total_seconds() if stamp else None
    fresh = age is not None and 0 <= age <= freshness
    endpoint_responded = source.http_status is not None and 200 <= source.http_status < 300
    identity = _attestation_valid(source)
    return {
        "provider_id": source.provider_id,
        "provider_name": source.provider_name,
        "host": parsed.hostname,
        "https": https,
        "timestamp_valid": stamp is not None,
        "age_seconds": round(age, 2) if age is not None else None,
        "fresh": fresh,
        "endpoint_responded": endpoint_responded,
        "provider_identity_confirmed": identity,
        "attestation_valid": identity,
        "payload_hash_present": bool(source.payload_hash),
        "claims_present": bool(source.claims),
        "claims_fingerprint": hashlib.sha256(json.dumps(source.claims, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest() if source.claims else None,
        "independence_group": source.independence_group or source.provider_id,
        "eligible_as_supporting_observation": https and fresh and endpoint_responded and bool(source.claims),
    }


def assess_evidence(request: EvidenceAssessmentRequest, now: datetime | None = None) -> dict[str, Any]:
    """Classify supplied observations without confusing reachability with truth."""
    now = now or datetime.now(timezone.utc)
    checks = [_source_check(item, now, request.expected_freshness_seconds) for item in request.observations]
    eligible = [item for item in checks if item["eligible_as_supporting_observation"]]
    independent_groups = {item["independence_group"] for item in eligible}
    claim_cohorts: dict[str, set[str]] = {}
    for item in eligible:
        claim_cohorts.setdefault(item["claims_fingerprint"], set()).add(item["independence_group"])
    matching_fingerprint = max(claim_cohorts, key=lambda key: len(claim_cohorts[key]), default=None)
    matching_groups = claim_cohorts.get(matching_fingerprint, set()) if matching_fingerprint else set()
    identified_groups = {
        item["independence_group"] for item in eligible
        if item["provider_identity_confirmed"] and item["claims_fingerprint"] == matching_fingerprint
    }
    conflicts = request.known_conflict or len(claim_cohorts) > 1
    if conflicts:
        status = "CONFLICTING"
    elif len(matching_groups) >= 2 and len(identified_groups) >= 2:
        status = "VERIFIED"
    elif len(matching_groups) >= 2:
        status = "CORROBORATED"
    elif len(eligible) >= 1:
        status = "PROVISIONAL"
    else:
        status = "UNVERIFIED"

    if status == "VERIFIED":
        data_use = "TRUSTED_DATA_PIPELINE"
    elif status in {"CORROBORATED", "PROVISIONAL"}:
        data_use = "RESTRICTED_ANALYSIS_ONLY"
    elif status == "CONFLICTING":
        data_use = "QUARANTINE_CONFLICT_REVIEW"
    else:
        data_use = "INVESTIGATION_ONLY"

    gaps: list[str] = []
    if not request.observations:
        gaps.append("Discover candidate providers and obtain independently observable source records.")
    if len(matching_groups) < 2:
        gaps.append("Find an independent provider that corroborates the same normalized claim; endpoint health alone is not corroboration.")
    if len(identified_groups) < 2:
        gaps.append("Confirm provider identity for two independent providers using valid server-side attestations.")
    if any(not item["fresh"] for item in checks):
        gaps.append("Refresh stale or invalidly timestamped observations.")
    if any(not item["https"] for item in checks):
        gaps.append("Prefer authenticated HTTPS endpoints; investigate insecure or malformed source URLs.")
    if conflicts:
        gaps.append("Compare raw claims, event/entity identifiers, timestamps and provider lineage; preserve both sides of the conflict.")
    if any(not item["payload_hash_present"] for item in eligible):
        gaps.append("Capture a payload fingerprint to make later evidence comparisons reproducible.")

    return {
        "policy_version": EIB_POLICY_VERSION,
        "subject": request.subject,
        "status": status,
        "data_use": data_use,
        "observation_count": len(checks),
        "eligible_observation_count": len(eligible),
        "independent_provider_count": len(independent_groups),
        "matching_claim_provider_count": len(matching_groups),
        "identity_confirmed_provider_count": len(identified_groups),
        "distinct_claim_fingerprints": len(claim_cohorts),
        "conflict_detected": conflicts,
        "observations": checks,
        "verification_gaps": list(dict.fromkeys(gaps)),
        "recommendation_authorized": False,
        "explanation": (
            "Connectivity is evidence that an endpoint responded, not proof that its claims are true. "
            "Corroborated and provisional observations may support restricted analysis while verification continues. "
            "Only independently identified, fresh, successful observations from at least two independent providers "
            "reach the verified evidence tier; this classification alone does not approve a prediction or release."
        ),
    }


@router.get("/status")
def eib_status() -> dict[str, Any]:
    return {
        "module": "EIB",
        "status": "ADAPTIVE_VERIFICATION_AVAILABLE",
        "policy_version": EIB_POLICY_VERSION,
        "operating_tiers": ["VERIFIED", "CORROBORATED", "PROVISIONAL", "UNVERIFIED", "CONFLICTING"],
        "principle": "Investigate unverified data instead of discarding it; never silently promote it to trusted data.",
        "autonomous_provider_discovery": False,
        "autonomous_code_mutation": False,
        "durable_evidence_store": "NOT_CONFIGURED",
    }


@router.post("/assess")
def eib_assess(payload: EvidenceAssessmentRequest) -> dict[str, Any]:
    return assess_evidence(payload)


@router.get("/verification-methods")
def verification_methods() -> dict[str, Any]:
    return {
        "status": "METHOD_CATALOG_AVAILABLE",
        "methods": [
            {"id": "PROVIDER_IDENTITY", "method": "Provider authentication, TLS hostname validation and documented ownership"},
            {"id": "INDEPENDENT_CORROBORATION", "method": "Compare independent providers and identify shared upstream dependencies"},
            {"id": "FRESHNESS", "method": "Validate timezone-aware observation timestamps against a domain-specific freshness window"},
            {"id": "PAYLOAD_INTEGRITY", "method": "Fingerprint raw payloads and retain immutable observation metadata"},
            {"id": "SCHEMA_AND_ENTITY", "method": "Validate schema, event/entity identifiers, units and market identity"},
            {"id": "CONFLICT_ANALYSIS", "method": "Preserve competing observations and investigate lineage, timing and definition differences"},
            {"id": "HISTORICAL_REPLAY", "method": "Replay known valid/invalid fixtures and compare results against registered expectations"},
        ],
        "development_rule": "New verification methods must be proposed, versioned, tested against fixtures, independently reviewed and logged before production use.",
    }
