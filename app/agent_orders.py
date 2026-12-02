"""Command doctrine and machine-readable standing orders for LION's sports agents.

This endpoint publishes the rules agents must follow. It does not pretend to
spawn independent workers or guarantee uptime; the existing ingestion loop
executes the current observation pipeline while the service is awake.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter

router = APIRouter(prefix="/api/v1/sports/agents", tags=["agent-command"])
ORDER_VERSION = "1.0"

STANDING_ORDERS: list[dict[str, Any]] = [
    {
        "command_id": "WATCH_ACTIVE_GAMES",
        "priority": "CRITICAL",
        "assigned_to": ["LIVE_OBSERVER"],
        "instruction": "Continuously monitor supported active events from approved data feeds. Detect score, clock, period, status, injury and play changes when the source supplies them.",
        "report_when": ["new_event", "score_change", "period_change", "status_change", "injury_update", "source_failure", "stale_feed"],
    },
    {
        "command_id": "CALCULATE_AND_EXPLAIN",
        "priority": "HIGH",
        "assigned_to": ["MATHEMATICAL_ANALYST"],
        "instruction": "Recalculate from timestamped source data. Show inputs, formula, sample size and uncertainty. Never invent missing statistics or present a calculation as a guaranteed outcome.",
        "report_when": ["material_stat_change", "model_output_change", "insufficient_sample", "missing_input"],
    },
    {
        "command_id": "CHALLENGE_AND_VERIFY",
        "priority": "CRITICAL",
        "assigned_to": ["INDEPENDENT_VERIFIER"],
        "instruction": "Independently check source identity, source timestamp, freshness, event identity, score consistency and conflicts. Reject unsupported or stale claims and identify which provider disagrees.",
        "report_when": ["verification_pass", "verification_fail", "source_conflict", "stale_data", "identity_mismatch"],
    },
    {
        "command_id": "REPORT_OR_ESCALATE",
        "priority": "CRITICAL",
        "assigned_to": ["LIVE_OBSERVER", "MATHEMATICAL_ANALYST", "INDEPENDENT_VERIFIER"],
        "instruction": "Every monitoring cycle must produce a structured acknowledgement: completed, partial, blocked or failed. Include event, source, source timestamp, retrieval timestamp, findings, confidence basis and next action. Never silently discard an error.",
        "report_when": ["cycle_complete", "partial_result", "blocked", "error", "no_live_events"],
    },
]

REPORT_SCHEMA: dict[str, Any] = {
    "required_fields": [
        "agent_id", "command_id", "event_id", "status", "source_name",
        "source_url", "source_observed_at", "retrieved_at", "findings",
        "limitations", "next_action",
    ],
    "allowed_status": ["COMPLETED", "PARTIAL", "BLOCKED", "FAILED", "NO_CHANGE"],
    "rules": [
        "Use the provider's event timestamp; retrieval time is not source time.",
        "A schedule listing is not a live observation.",
        "A broadcast listing is not proof of playable video.",
        "A single provider is not independent confirmation.",
        "No pick may be labelled verified unless the verifier passes.",
        "Missing or stale data must be reported, never silently filled in.",
        "Agents may analyze and recommend; they may not place bets or move money.",
    ],
}


@router.get("/orders")
def get_standing_orders() -> dict[str, Any]:
    """Return the current machine-readable command chain and reporting rules."""
    return {
        "system": "LION",
        "command_authority": "SYSTEM_STANDING_ORDERS",
        "order_version": ORDER_VERSION,
        "issued_at": datetime.now(timezone.utc).isoformat(),
        "execution_mode": "CURRENT_API_PIPELINE_NOT_INDEPENDENT_WORKER_FLEET",
        "orders": STANDING_ORDERS,
        "mandatory_report_contract": REPORT_SCHEMA,
        "operational_limit": (
            "The current service runs its ingestion loop only while its Render "
            "process is awake. Guaranteed 24/7 monitoring requires an always-on "
            "worker or scheduled job and durable report storage."
        ),
    }


@router.get("/readiness")
def agent_command_readiness() -> dict[str, Any]:
    """State clearly which command-chain capabilities are present vs missing."""
    return {
        "status": "COMMAND_DOCTRINE_PUBLISHED",
        "orders_loaded": len(STANDING_ORDERS),
        "report_contract_loaded": True,
        "independent_agent_processes": False,
        "durable_command_queue": False,
        "durable_report_storage": False,
        "continuous_uptime_guaranteed": False,
        "video_analysis_connected": False,
        "next_required_build": [
            "persistent command and report storage",
            "separate worker processes with per-agent heartbeats",
            "scheduled ingestion independent of web-process sleep",
            "source-specific timestamp and conflict validation",
            "authorized video provider integration before any video claims",
        ],
    }
