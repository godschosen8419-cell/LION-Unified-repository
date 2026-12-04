"""EIB evidence gate: provenance, freshness, integrity and independent corroboration.

This module never fetches arbitrary URLs. It evaluates evidence already collected by
BERGAN/provider adapters and refuses to label unverified evidence as verified.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

from fastapi import APIRouter

router = APIRouter()

# Provider identities are explicit. ESPN is useful schedule metadata but is not
# treated as an official league feed or bookmaker source.
TRUSTED_SOURCES = {
    "espn": {"domains": {"site.api.espn.com"}, "class": "unofficial_metadata"},
    "the_odds_api": {"domains": {"api.the-odds-api.com"}, "class": "licensed_market_aggregator"},
    "sportsdataio": {"domains": {"api.sportsdata.io"}, "class": "commercial_sports_data"},
    "open_meteo": {"domains": {"api.open-meteo.com"}, "class": "weather_aggregator"},
    "noaa_nws": {"domains": {"api.weather.gov"}, "class": "official_government"},
    "met_norway": {"domains": {"api.met.no"}, "class": "national_meteorological_service"},
    "google_gemini": {"domains": {"generativelanguage.googleapis.com"}, "class": "model_provider"},
}

MAX_AGE_SECONDS = {
    "live_score": 180,
    "odds": 120,
    "injury": 900,
    "weather": 1800,
    "schedule": 86400,
    "historical": 31536000,
    "general": 3600,
}


def _parse_time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamp_must_include_timezone")
    return parsed.astimezone(timezone.utc)


def _payload_hash(payload: Any) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _read_payload_path(payload: Any, path: str) -> Any:\n    value = payload\n    for part in path.split("."):\n        if isinstance(value, dict) and part in value:\n            value = value[part]\n        elif isinstance(value, list) and part.isdigit() and int(part) < len(value):\n            value = value[int(part)]\n        else:\n            raise KeyError(path)\n    return value\n\ndef _verify_one(item: dict[str, Any], now: datetime, max_age: int) -> dict[str, Any]:
    source_id = str(item.get("source_id", "")).strip().lower()
    source = TRUSTED_SOURCES.get(source_id)
    if not source:
        return {"source_id": source_id or None, "status": "UNTRUSTED_SOURCE", "accepted": False}

    url = str(item.get("url", "")).strip()
    parsed_url = urlparse(url)
    if parsed_url.scheme != "https" or parsed_url.hostname not in source["domains"]:
        return {"source_id": source_id, "status": "SOURCE_URL_MISMATCH", "accepted": False}

    if item.get("http_status") != 200:
        return {"source_id": source_id, "status": "UPSTREAM_NOT_SUCCESSFUL", "accepted": False}

    payload = item.get("payload")
    if payload is None or payload == {} or payload == []:
        return {"source_id": source_id, "status": "EMPTY_PAYLOAD", "accepted": False}

    try:
        retrieved_at = _parse_time(str(item.get("retrieved_at", "")))
    except (TypeError, ValueError):
        return {"source_id": source_id, "status": "INVALID_TIMESTAMP", "accepted": False}

    age = (now - retrieved_at).total_seconds()
    if age < -60:
        return {"source_id": source_id, "status": "FUTURE_TIMESTAMP", "accepted": False}
    if age > max_age:
        return {"source_id": source_id, "status": "STALE_DATA", "accepted": False,
                "age_seconds": int(age)}

    declared_count = item.get("declared_count")
    record_count = item.get("record_count")
    if declared_count is not None and record_count is not None and declared_count != record_count:
        return {"source_id": source_id, "status": "INCOMPLETE_DATA", "accepted": False,
                "declared_count": declared_count, "record_count": record_count}

    return {
        "source_id": source_id, "status": "SOURCE_EVIDENCE_ACCEPTED", "accepted": True,
        "source_class": source["class"], "url": url, "retrieved_at": retrieved_at.isoformat(),
        "age_seconds": max(0, int(age)), "payload_sha256": _payload_hash(payload),
        "record_count": record_count,
    }


def verify_evidence(request: dict[str, Any], now: datetime | None = None) -> dict[str, Any]:
    """Evaluate source evidence; never infer authentication from a configured key."""
    now = now or datetime.now(timezone.utc)
    data_type = str(request.get("data_type", "general")).lower()
    max_age = int(request.get("max_age_seconds") or MAX_AGE_SECONDS.get(data_type, 3600))
    evidence = request.get("evidence")
    if not isinstance(evidence, list) or not evidence:
        return {"status": "REJECTED", "verified": False, "reason": "NO_SOURCE_EVIDENCE",
                "evidence": [], "retrieved_at": now.isoformat()}

    checks = [\n        _verify_one(item, now, max_age) if isinstance(item, dict)\n        else {"source_id": None, "status": "INVALID_EVIDENCE_RECORD", "accepted": False}\n        for item in evidence\n    ]
    accepted = [item for item in checks if item.get("accepted")]
    distinct_sources = {item["source_id"] for item in accepted}

    # Facts are caller-normalized keys, e.g. event:123:home_score. A fact is
    # corroborated only when the same key/value appears in two accepted sources.
    fact_sources: dict[str, dict[str, set[str]]] = {}
    for item in evidence:
        if not isinstance(item, dict) or item.get("source_id") not in distinct_sources:
            continue
        for fact in item.get("facts", []) if isinstance(item.get("facts", []), list) else []:
            if not isinstance(fact, dict) or "key" not in fact or "value" not in fact:
                continue
            value = json.dumps(fact["value"], sort_keys=True, separators=(",", ":"))
            fact_sources.setdefault(str(fact["key"]), {}).setdefault(value, set()).add(item["source_id"])

    corroborated_facts = [
        {"key": key, "value": json.loads(value), "source_count": len(source_ids)}
        for key, values in fact_sources.items()
        for value, source_ids in values.items() if len(source_ids) >= 2
    ]
    critical = bool(request.get("require_independent_corroboration", data_type in {"live_score", "odds", "injury"}))
    corroboration_ok = bool(corroborated_facts) if critical else True
    source_ok = len(accepted) > 0
    verified = source_ok and corroboration_ok and len(accepted) == len(checks)

    if verified:
        status, reason = "VERIFIED", "ALL_EVIDENCE_PASSED"
    elif not source_ok:
        status, reason = "REJECTED", "NO_ACCEPTED_SOURCE_EVIDENCE"
    elif not corroboration_ok:
        status, reason = "REVIEW_REQUIRED", "INDEPENDENT_CORROBORATION_MISSING"
    else:
        status, reason = "REVIEW_REQUIRED", "ONE_OR_MORE_EVIDENCE_CHECKS_FAILED"

    return {
        "status": status, "verified": verified, "reason": reason,
        "data_type": data_type, "distinct_accepted_sources": sorted(distinct_sources),
        "accepted_source_count": len(accepted), "corroborated_facts": corroborated_facts,
        "checks": checks, "retrieved_at": now.isoformat(),
        "policy": "A configured credential is not proof of authentication; provider HTTP evidence and data provenance are required.",
    }


@router.get("/api/v1/eib/sources", tags=["eib"])
def eib_sources() -> dict[str, Any]:
    return {"sources": [
        {"id": source_id, "domains": sorted(meta["domains"]), "class": meta["class"]}
        for source_id, meta in TRUSTED_SOURCES.items()
    ]}


@router.post("/api/v1/eib/verify-data", tags=["eib"])
def eib_verify_data(payload: dict[str, Any]) -> dict[str, Any]:
    """Verify BERGAN-collected evidence before downstream intelligence consumes it."""
    return verify_evidence(payload)
