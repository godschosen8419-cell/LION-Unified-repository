"""EIB evidence gate for source provenance, freshness, integrity and corroboration."""
from __future__ import annotations

import hashlib
import json
import os
import secrets
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

from fastapi import APIRouter, Header, HTTPException

router = APIRouter()

# Source IDs represent upstream providers, not wrappers or package names.
TRUSTED_SOURCES = {
    "espn": {"domains": {"site.api.espn.com"}, "class": "unofficial_metadata",
             "independent_group": "espn", "requires_auth": False},
    "mlb_stats": {"domains": {"statsapi.mlb.com"}, "class": "league_public_data",
                  "independent_group": "mlb_stats", "requires_auth": False},
    "mlb_statcast": {"domains": {"baseballsavant.mlb.com"}, "class": "league_public_tracking_data",
                     "independent_group": "mlb_statcast", "requires_auth": False},
    "nhl_api": {"domains": {"api-web.nhle.com", "api.nhle.com", "records.nhl.com"},
                "class": "league_public_data", "independent_group": "nhl_api", "requires_auth": False},
    "nba_stats": {"domains": {"stats.nba.com"}, "class": "league_public_data_access_gated",
                  "independent_group": "nba_stats", "requires_auth": False},
    "the_odds_api": {"domains": {"api.the-odds-api.com"}, "class": "market_aggregator",
                     "independent_group": "the_odds_api", "requires_auth": True},
    "sportsdataio": {"domains": {"api.sportsdata.io"}, "class": "commercial_sports_data",
                     "independent_group": "sportsdataio", "requires_auth": True},
    "open_meteo": {"domains": {"api.open-meteo.com"}, "class": "weather_aggregator",
                   "independent_group": "open_meteo", "requires_auth": False},
    "noaa_nws": {"domains": {"api.weather.gov"}, "class": "official_government",
                 "independent_group": "noaa_nws", "requires_auth": False},
    "met_norway": {"domains": {"api.met.no"}, "class": "national_meteorological_service",
                   "independent_group": "met_norway", "requires_auth": False},
    "google_gemini": {"domains": {"generativelanguage.googleapis.com"}, "class": "model_provider",
                      "independent_group": "google_gemini", "requires_auth": True},
}

MAX_AGE_SECONDS = {
    "live_score": 180, "odds": 120, "injury": 900, "weather": 1800,
    "schedule": 86400, "historical": 31536000, "general": 3600,
}


def _parse_time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamp_must_include_timezone")
    return parsed.astimezone(timezone.utc)


def _payload_hash(payload: Any) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _read_payload_path(payload: Any, path: str) -> Any:
    value = payload
    for part in path.split("."):
        if isinstance(value, dict) and part in value:
            value = value[part]
        elif isinstance(value, list) and part.isdigit() and int(part) < len(value):
            value = value[int(part)]
        else:
            raise KeyError(path)
    return value


def _verify_one(item: dict[str, Any], now: datetime, max_age: int) -> dict[str, Any]:
    source_id = str(item.get("source_id", "")).strip().lower()
    source = TRUSTED_SOURCES.get(source_id)
    if not source:
        return {"source_id": source_id or None, "status": "UNTRUSTED_SOURCE", "accepted": False}

    parsed_url = urlparse(str(item.get("url", "")).strip())
    if parsed_url.scheme != "https" or parsed_url.hostname not in source["domains"]:
        return {"source_id": source_id, "status": "SOURCE_URL_MISMATCH", "accepted": False}
    if item.get("http_status") != 200:
        return {"source_id": source_id, "status": "UPSTREAM_NOT_SUCCESSFUL", "accepted": False}
    if source["requires_auth"] and item.get("authenticated") is not True:
        return {"source_id": source_id, "status": "AUTHENTICATION_NOT_PROVEN", "accepted": False}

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

    grounded_facts = []
    facts = item.get("facts", [])
    if not isinstance(facts, list):
        return {"source_id": source_id, "status": "INVALID_FACTS", "accepted": False}
    for fact in facts:
        if not isinstance(fact, dict) or not isinstance(fact.get("path"), str) or "value" not in fact:
            return {"source_id": source_id, "status": "UNGROUNDED_FACT", "accepted": False}
        try:
            actual = _read_payload_path(payload, fact["path"])
        except KeyError:
            return {"source_id": source_id, "status": "FACT_NOT_IN_PAYLOAD", "accepted": False}
        if actual != fact["value"]:
            return {"source_id": source_id, "status": "FACT_VALUE_MISMATCH", "accepted": False}
        grounded_facts.append({
            "key": str(fact.get("key", fact["path"])),
            "value": fact["value"],
        })

    return {
        "source_id": source_id, "status": "SOURCE_EVIDENCE_ACCEPTED", "accepted": True,
        "source_class": source["class"], "independent_group": source["independent_group"],
        "authenticated": bool(item.get("authenticated")) if source["requires_auth"] else None,
        "endpoint": f"https://{parsed_url.hostname}{parsed_url.path}", "retrieved_at": retrieved_at.isoformat(),
        "age_seconds": max(0, int(age)), "payload_sha256": _payload_hash(payload),
        "record_count": record_count, "grounded_facts": grounded_facts,
    }


def verify_evidence(request: dict[str, Any], now: datetime | None = None) -> dict[str, Any]:
    """Evaluate BERGAN evidence; never infer authentication from a configured key."""
    now = now or datetime.now(timezone.utc)
    data_type = str(request.get("data_type", "general")).lower()
    max_age = int(request.get("max_age_seconds") or MAX_AGE_SECONDS.get(data_type, 3600))
    evidence = request.get("evidence")
    if not isinstance(evidence, list) or not evidence:
        return {"status": "REJECTED", "verified": False, "reason": "NO_SOURCE_EVIDENCE",
                "checks": [], "retrieved_at": now.isoformat()}

    checks = [
        _verify_one(item, now, max_age) if isinstance(item, dict)
        else {"source_id": None, "status": "INVALID_EVIDENCE_RECORD", "accepted": False}
        for item in evidence
    ]
    accepted = [item for item in checks if item.get("accepted")]
    independent_groups = {item["independent_group"] for item in accepted}

    fact_sources: dict[str, dict[str, set[str]]] = {}
    for checked in accepted:
        for fact in checked["grounded_facts"]:
            value = json.dumps(fact["value"], sort_keys=True, separators=(",", ":"))
            fact_sources.setdefault(fact["key"], {}).setdefault(value, set()).add(
                checked["independent_group"]
            )

    corroborated_facts = [
        {"key": key, "value": json.loads(value), "independent_source_count": len(groups)}
        for key, values in fact_sources.items()
        for value, groups in values.items() if len(groups) >= 2
    ]
    corroboration_setting = request.get("require_independent_corroboration")
    critical = (data_type in {"live_score", "odds", "injury"}
                if corroboration_setting is None else bool(corroboration_setting))
    corroboration_ok = bool(corroborated_facts) if critical else True
    verified = bool(accepted) and corroboration_ok and len(accepted) == len(checks)

    if verified:
        status, reason = "VERIFIED", "ALL_EVIDENCE_PASSED"
    elif not accepted:
        status, reason = "REJECTED", "NO_ACCEPTED_SOURCE_EVIDENCE"
    elif not corroboration_ok:
        status, reason = "REVIEW_REQUIRED", "INDEPENDENT_CORROBORATION_MISSING"
    else:
        status, reason = "REVIEW_REQUIRED", "ONE_OR_MORE_EVIDENCE_CHECKS_FAILED"

    return {
        "status": status, "verified": verified, "reason": reason,
        "data_type": data_type, "distinct_accepted_sources": sorted(
            item["source_id"] for item in accepted
        ),
        "independent_source_groups": sorted(independent_groups),
        "accepted_source_count": len(accepted), "corroborated_facts": corroborated_facts,
        "checks": checks, "retrieved_at": now.isoformat(),
        "policy": "Credentialed providers require explicit authentication evidence; facts must match raw payloads; critical data needs independent corroboration.",
    }


@router.get("/api/v1/eib/sources", tags=["eib"])
def eib_sources() -> dict[str, Any]:
    return {"sources": [
        {"id": source_id, "domains": sorted(meta["domains"]), "class": meta["class"],
         "independent_group": meta["independent_group"], "requires_auth": meta["requires_auth"]}
        for source_id, meta in TRUSTED_SOURCES.items()
    ]}


@router.post("/api/v1/eib/verify-data", tags=["eib"])
def eib_verify_data(payload: dict[str, Any], x_lion_eib_token: str | None = Header(default=None)) -> dict[str, Any]:
    """Verify BERGAN-collected evidence; external calls fail closed without an internal token."""
    expected = os.getenv("EIB_INTERNAL_TOKEN", "").strip()
    if not expected:
        raise HTTPException(status_code=503, detail="EIB_INTERNAL_TOKEN is not configured")
    if not x_lion_eib_token or not secrets.compare_digest(x_lion_eib_token, expected):
        raise HTTPException(status_code=401, detail="Invalid internal EIB token")
    return verify_evidence(payload)
