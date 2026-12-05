"""Unified LION orchestration pipeline.

This coordinator connects the existing BERGAN provider routes, ESPN/broadcast
feeds, sports analysis engines and agent governance into one traceable request
path. It never fabricates a probability or upgrades an unverified signal into
a betting recommendation.
"""
from __future__ import annotations

import os
import uuid
import hashlib
import json
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel

from app.modules import MODULES
from app.sports_engines import ComparativeAnalysisInput, analyze_engines
from app.eib_verification import EvidenceAssessmentRequest, SourceObservation, assess_evidence

router = APIRouter(prefix="/api/v1/intelligence/pipeline", tags=["lion-unified-pipeline"])

PIPELINE_VERSION = "1.0.0"

NODES: list[dict[str, Any]] = [
    {"id": "BERGAN", "role": "gateway_and_request_orchestration", "stage": 1},
    {"id": "INGEST", "role": "provider_and_event_data_ingestion", "stage": 2},
    {"id": "EVIDENCE", "role": "source_provenance_and_freshness", "stage": 3},
    {"id": "BAI", "role": "mathematical_and_statistical_analysis", "stage": 4},
    {"id": "AIOE", "role": "data_quality_and_analysis_optimization", "stage": 5},
    {"id": "AIDRA", "role": "diagnostics_and_repair_recommendations", "stage": 6},
    {"id": "EIB", "role": "governance_and_recommendation_gate", "stage": 7},
    {"id": "SHI-LANG", "role": "versioned_agent_message_envelopes", "stage": 8},
    {"id": "OUTPUT", "role": "auditable_result_for_android_client", "stage": 9},
]

EDGES = [
    ["BERGAN", "INGEST"], ["INGEST", "EVIDENCE"], ["EVIDENCE", "BAI"],
    ["BAI", "AIOE"], ["AIOE", "AIDRA"], ["AIDRA", "EIB"],
    ["EIB", "SHI-LANG"], ["SHI-LANG", "OUTPUT"],
    ["EIB", "BAI", "feedback_requires_new_evidence"],
]

MODULE_EXECUTION = {
    "BERGAN": {"state": "ACTIVE", "scope": "FastAPI gateway and unified route orchestration"},
    "BAI": {"state": "PARTIAL", "scope": "Deterministic comparative sports calculations; advanced research models remain to be integrated"},
    "AIOE": {"state": "ADVISORY", "scope": "Identifies missing inputs and data-quality improvements; does not retrain or alter models"},
    "AIDRA": {"state": "DIAGNOSTICS", "scope": "Reports blocked stages and actionable integration gaps; no autonomous code mutation"},
    "EIB": {"state": "ACTIVE_GATE", "scope": "Blocks unsupported picks and preserves provenance requirements"},
    "SHI-LANG": {"state": "SCHEMA_ACTIVE", "scope": "Versioned, traceable JSON envelopes for agent handoffs"},
}

def _utc() -> str:
    return datetime.now(timezone.utc).isoformat()

def _provider_readiness() -> dict[str, Any]:
    return {
        "the_odds_api": bool(os.getenv("ODDS_API_KEY", "").strip()),
        "sportsdataio": bool(os.getenv("SPORTS_DATA_API_KEY", "").strip()),
        "weatherapi": bool(os.getenv("WEATHER_API_KEY", "").strip()),
        "open_meteo": True,
        "espn_public_feeds": True,
        "database_url_configured": bool(os.getenv("DATABASE_URL", "").strip()),
    }

def _source_evidence(payload: ComparativeAnalysisInput) -> dict[str, Any]:
    context = payload.context or {}
    required = ["source_name", "source_url", "source_observed_at"]
    supplied = {key: context.get(key) for key in required}
    missing = [key for key, value in supplied.items() if not value]
    observed_at = context.get("source_observed_at")
    fresh = False
    if observed_at:
        try:
            stamp = datetime.fromisoformat(str(observed_at).replace("Z", "+00:00"))
            if stamp.tzinfo is not None:
                age = (datetime.now(timezone.utc) - stamp.astimezone(timezone.utc)).total_seconds()
                fresh = 0 <= age <= 180
            else:
                age = None
        except (TypeError, ValueError):
            age = None
    else:
        age = None
    return {
        "provided": supplied,
        "missing_fields": missing,
        "age_seconds": round(age, 2) if age is not None else None,
        "fresh_within_180_seconds": fresh,
        "source_url_https": str(context.get("source_url", "")).startswith("https://"),
        "source_verified": context.get("source_verified") is True,
        "complete": not missing,
    }

def _optimization_findings(payload: ComparativeAnalysisInput, analysis: dict[str, Any], evidence: dict[str, Any]) -> dict[str, Any]:
    actions: list[str] = []
    if not evidence["complete"]:
        actions.append("Attach source_name, source_url and timezone-aware source_observed_at to every observation.")
    if not evidence["fresh_within_180_seconds"]:
        actions.append("Refresh live score, clock, lineup and odds observations before analysis.")
    if not payload.team_stats or not payload.opponent_stats:
        actions.append("Supply opponent-comparable team statistics with sport-appropriate denominators.")
    if payload.odds_decimal is None:
        actions.append("Connect a timestamped bookmaker price before evaluating market value.")
    elif payload.model_probability is None:
        actions.append("Do not calculate an edge until a validated probability model supplies its estimate.")
    if not payload.player_workloads:
        actions.append("Add verified minutes, substitutions and workload observations where relevant.")
    if not payload.context.get("venue") or not payload.context.get("weather"):
        actions.append("Enrich venue and weather context when the sport and venue make it material.")
    return {
        "agent": "AIOE",
        "state": "ADVISORY_ONLY",
        "actions": actions,
        "engine_count": analysis.get("engine_count", 0),
        "does_not_change_model_outputs": True,
    }

def _diagnostics(analysis: dict[str, Any], evidence: dict[str, Any], providers: dict[str, Any]) -> dict[str, Any]:
    blocked = [item["engine_id"] for item in analysis.get("engines", []) if str(item.get("status", "")).startswith("BLOCKED")]
    adaptive = evidence.get("adaptive_assessment", {})
    missing_providers = [name for name, ready in providers.items() if ready is False]
    issues = []
    if adaptive.get("status", "UNVERIFIED") != "VERIFIED":
        issues.append("EIB evidence tier is " + str(adaptive.get("status", "UNVERIFIED")) + "; trusted release remains blocked.")
    if adaptive.get("status") == "CONFLICTING":
        issues.append("EIB detected conflicting source evidence; quarantine and reconcile before trusted use.")
    if adaptive.get("eligible_observation_count", 0) == 0:
        issues.append("No current eligible source observations were supplied to EIB.")
    if blocked:
        issues.append("Some analytical engines lack required inputs: " + ", ".join(blocked))
    if missing_providers:
        issues.append("Provider credentials or connections are not ready: " + ", ".join(missing_providers))
    if not providers["database_url_configured"]:
        issues.append("DATABASE_URL is not configured; durable cross-restart persistence is not available.")
    return {
        "agent": "AIDRA",
        "state": "DIAGNOSTICS_ONLY",
        "issue_count": len(issues),
        "issues": issues,
        "blocked_engines": blocked,
        "autonomous_repairs_performed": False,
    }

def _adaptive_evidence_assessment(payload: ComparativeAnalysisInput) -> dict[str, Any]:
    context = payload.context or {}
    raw_sources = context.get("source_observations", context.get("sources", []))
    observations: list[SourceObservation] = []
    invalid_count = 0
    if isinstance(raw_sources, list):
        for item in raw_sources:
            try:
                observations.append(SourceObservation.model_validate(item))
            except Exception:
                invalid_count += 1
    request = EvidenceAssessmentRequest(
        subject=f"{payload.sport}:{payload.event_id}",
        observations=observations,
        expected_freshness_seconds=int(context.get("expected_freshness_seconds", 180)),
        known_conflict=bool(context.get("known_source_conflict", False)),
    )
    result = assess_evidence(request)
    result["invalid_observation_count"] = invalid_count
    if invalid_count:
        result["verification_gaps"].append("One or more source observations failed schema validation; inspect and resubmit them.")
    return result


def _governance(payload: ComparativeAnalysisInput, evidence: dict[str, Any]) -> dict[str, Any]:
    context = payload.context or {}
    adaptive = evidence.get("adaptive_assessment", {})
    tier = adaptive.get("status", "UNVERIFIED")
    eligible_count = adaptive.get("eligible_observation_count", 0)
    checks = {
        "adaptive_evidence_assessed": tier in {"VERIFIED", "CORROBORATED", "PROVISIONAL", "UNVERIFIED", "CONFLICTING"},
        "source_provenance_present": eligible_count > 0,
        "source_independently_verified": tier == "VERIFIED",
        "no_unresolved_source_conflict": tier != "CONFLICTING",
        "probability_present": payload.model_probability is not None,
        "probability_source_present": bool(context.get("model_probability_source")),
        "model_calibration_attested": context.get("model_calibration_status") == "CALIBRATED",
        "market_price_present": payload.odds_decimal is not None,
        "market_timestamp_present": bool(context.get("market_timestamp")),
        "opposing_market_prices_for_vig": bool(context.get("opposing_market_prices")),
    }
    restricted_analysis_allowed = tier in {"VERIFIED", "CORROBORATED", "PROVISIONAL"}
    return {
        "agent": "EIB",
        "state": (
            "VERIFIED_EVIDENCE_REVIEW_REQUIRED" if tier == "VERIFIED"
            else "RESTRICTED_ANALYSIS_ALLOWED" if restricted_analysis_allowed
            else "INVESTIGATION_ONLY" if tier == "UNVERIFIED"
            else "QUARANTINE_CONFLICT_REVIEW"
        ),
        "evidence_tier": tier,
        "data_use": adaptive.get("data_use", "INVESTIGATION_ONLY"),
        "verification_gaps": adaptive.get("verification_gaps", []),
        "checks": checks,
        "restricted_analysis_allowed": restricted_analysis_allowed,
        "recommendation_authorized": False,
        "reason": "Adaptive evidence tiers permit investigation and clearly labeled restricted analysis while verification continues. No tier in this integration automatically authorizes a prediction, scoreboard publication, or wager; calibration, end-to-end release gates, and independent review remain separate requirements.",
    }

def _message_envelope(trace_id: str, agent: str, payload: dict[str, Any]) -> dict[str, Any]:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return {
        "protocol": "SHI-LANG",
        "protocol_version": "1.1.0",
        "schema_uri": "urn:lion:shi-lang:envelope:1.1.0",
        "trace_id": trace_id,
        "correlation_id": trace_id,
        "message_id": str(uuid.uuid4()),
        "sender": agent,
        "recipient": "BERGAN",
        "message_type": "FINDING",
        "created_at": _utc(),
        "expires_at": None,
        "content_type": "application/json",
        "payload_sha256": hashlib.sha256(canonical).hexdigest(),
        "payload": payload,
    }

@router.get("/graph")
def pipeline_graph() -> dict[str, Any]:
    return {
        "system": "LION Unified",
        "gateway": "BERGAN",
        "pipeline_version": PIPELINE_VERSION,
        "nodes": NODES,
        "edges": EDGES,
        "module_execution": MODULE_EXECUTION,
        "registered_modules": MODULES,
    }

@router.get("/status")
def pipeline_status() -> dict[str, Any]:
    providers = _provider_readiness()
    return {
        "system": "LION Unified",
        "pipeline_version": PIPELINE_VERSION,
        "status": "PARTIALLY_INTEGRATED",
        "retrieved_at": _utc(),
        "providers": providers,
        "provider_ready_count": sum(1 for value in providers.values() if value),
        "provider_count": len(providers),
        "persistent_storage": "CONFIGURED" if providers["database_url_configured"] else "NOT_CONFIGURED",
        "agent_execution": MODULE_EXECUTION,
        "honesty_rule": "A configured credential is not proof of a successful upstream request; a registered module is not proof of a completed engine.",
    }

@router.post("/analyze")
def run_unified_analysis(payload: ComparativeAnalysisInput) -> dict[str, Any]:
    trace_id = str(uuid.uuid4())
    providers = _provider_readiness()
    evidence = _source_evidence(payload)
    evidence["adaptive_assessment"] = _adaptive_evidence_assessment(payload)
    analysis = analyze_engines(payload)
    optimization = _optimization_findings(payload, analysis, evidence)
    diagnostics = _diagnostics(analysis, evidence, providers)
    governance = _governance(payload, evidence)

    agent_payloads = {
        "BAI": {"state": "PARTIAL", "analysis": analysis},
        "AIOE": optimization,
        "AIDRA": diagnostics,
        "EIB": governance,
    }
    messages = [_message_envelope(trace_id, name, result) for name, result in agent_payloads.items()]
    messages.append(_message_envelope(trace_id, "SHI-LANG", {
        "state": "SCHEMA_ACTIVE",
        "handoff_order": ["BAI", "AIOE", "AIDRA", "EIB", "OUTPUT"],
        "message_count": len(messages),
    }))

    return {
        "system": "LION Unified",
        "gateway": "BERGAN",
        "trace_id": trace_id,
        "pipeline_version": PIPELINE_VERSION,
        "status": "RESTRICTED_ANALYSIS_AVAILABLE_RELEASE_BLOCKED" if governance["restricted_analysis_allowed"] else ("CONFLICT_REVIEW_REQUIRED" if governance["evidence_tier"] == "CONFLICTING" else "INVESTIGATION_ONLY_RELEASE_BLOCKED"),
        "event_id": payload.event_id,
        "sport": payload.sport,
        "evidence": evidence,
        "providers": providers,
        "analysis": analysis,
        "optimization": optimization,
        "diagnostics": diagnostics,
        "governance": governance,
        "agent_messages": messages,
        "persistence": "NOT_CONFIGURED" if not providers["database_url_configured"] else "DATABASE_CONFIGURED_STORAGE_ADAPTER_PENDING",
        "limitations": [
            "This pipeline orchestrates existing analysis code; it does not create a trained predictive model.",
            "Provider readiness flags show credential presence only, not successful live authentication.",
            "No betting recommendation or wager is generated by this endpoint.",
        ],
    }
