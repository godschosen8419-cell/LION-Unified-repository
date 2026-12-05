"""Private LION research and blind-video evaluation workspaces.

All routes inherit BERGAN's owner-only middleware. This module records research
and prediction/evaluation workflows; it does not scrape competitor services,
bypass video licensing, or claim to run computer vision without an approved
video adapter. State is in-memory until the durable LION repository is wired.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

router = APIRouter(prefix="/api/v1/internal-labs", tags=["private-internal-labs"])

_RESEARCH: dict[str, dict[str, Any]] = {}
_DIRECTIVES: dict[str, dict[str, Any]] = {}
_SESSIONS: dict[str, dict[str, Any]] = {}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ResearchReview(StrictModel):
    system_name: str = Field(min_length=2, max_length=120)
    source_url: str | None = Field(default=None, max_length=1000)
    source_type: Literal["public_documentation", "public_pick_history", "manual_observation", "licensed_dataset"]
    sport: str = Field(min_length=2, max_length=60)
    methodology: str = Field(min_length=10, max_length=5000)
    observed_sample_size: int = Field(ge=0, le=1_000_000)
    observed_metrics: dict[str, float] = Field(default_factory=dict)
    strengths: list[str] = Field(default_factory=list, max_length=30)
    limitations: list[str] = Field(default_factory=list, max_length=30)
    notes: str | None = Field(default=None, max_length=3000)


class DirectiveDraft(StrictModel):
    title: str = Field(min_length=4, max_length=160)
    hypothesis: str = Field(min_length=10, max_length=3000)
    proposed_change: str = Field(min_length=10, max_length=5000)
    target_module: str = Field(min_length=2, max_length=80)
    success_metric: str = Field(min_length=2, max_length=120)
    minimum_test_samples: int = Field(default=30, ge=5, le=100000)
    research_review_id: str | None = None


class DirectiveTest(StrictModel):
    sample_size: int = Field(ge=0, le=1_000_000)
    baseline_metric: float
    candidate_metric: float
    metric_direction: Literal["higher_is_better", "lower_is_better"]
    notes: str | None = Field(default=None, max_length=3000)


class BlindSessionCreate(StrictModel):
    event_id: str = Field(min_length=1, max_length=160)
    sport: str = Field(min_length=2, max_length=60)
    league: str = Field(min_length=2, max_length=60)
    home_team: str = Field(min_length=1, max_length=120)
    away_team: str = Field(min_length=1, max_length=120)
    footage_reference: str = Field(min_length=8, max_length=1000)
    footage_source: str = Field(min_length=2, max_length=120)
    rights_confirmed: bool
    result_blindness_confirmed: bool
    model_version: str = Field(min_length=1, max_length=80)


class BlindPrediction(StrictModel):
    selection: str = Field(min_length=1, max_length=300)
    rationale: str = Field(min_length=10, max_length=5000)
    probability: float | None = Field(default=None, ge=0, le=1)
    input_manifest_hash: str = Field(min_length=32, max_length=128)
    model_version: str = Field(min_length=1, max_length=80)


class OutcomeReveal(StrictModel):
    winning_side: str = Field(min_length=1, max_length=120)
    final_home_score: float = Field(ge=0)
    final_away_score: float = Field(ge=0)
    outcome_source: str = Field(min_length=8, max_length=1000)
    outcome_observed_at: str = Field(min_length=10, max_length=80)


@router.get("/status")
def internal_labs_status() -> dict[str, Any]:
    return {
        "access": "OWNER_ONLY_INHERITED_FROM_BERGAN",
        "public_visibility": False,
        "sports_research_lab": {
            "purpose": "Study public/authorized competitor pick methodologies; evaluate LION; propose and test model directives.",
            "review_count": len(_RESEARCH),
            "directive_count": len(_DIRECTIVES),
        },
        "video_intelligence_lab": {
            "purpose": "Blind historical-game analysis and post-prediction evaluation.",
            "session_count": len(_SESSIONS),
            "prediction_agents_receive_outcomes": False,
            "video_ingestion": "NOT_CONNECTED_PROVIDER_ADAPTER_REQUIRED",
        },
        "persistence": "IN_MEMORY_TEMPORARY",
        "autonomous_model_changes": False,
        "note": "Research records and blind-evaluation controls are implemented. Durable storage and licensed video/model adapters remain integration tasks.",
    }


@router.post("/research/reviews")
def create_research_review(payload: ResearchReview) -> dict[str, Any]:
    review_id = str(uuid4())
    item = {"review_id": review_id, **payload.model_dump(), "created_at": _now(), "visibility": "INTERNAL_ONLY"}
    _RESEARCH[review_id] = item
    return item


@router.get("/research/reviews")
def list_research_reviews(limit: int = 50) -> dict[str, Any]:
    if not 1 <= limit <= 200:
        raise HTTPException(status_code=422, detail="limit must be between 1 and 200")
    items = sorted(_RESEARCH.values(), key=lambda x: x["created_at"], reverse=True)[:limit]
    return {"reviews": items, "count": len(items), "visibility": "INTERNAL_ONLY"}


@router.post("/directives")
def draft_directive(payload: DirectiveDraft) -> dict[str, Any]:
    if payload.research_review_id and payload.research_review_id not in _RESEARCH:
        raise HTTPException(status_code=404, detail="Research review not found")
    directive_id = str(uuid4())
    item = {
        "directive_id": directive_id, **payload.model_dump(),
        "status": "PROPOSED_NOT_ACTIVE", "test_result": None,
        "created_at": _now(), "approved_at": None,
    }
    _DIRECTIVES[directive_id] = item
    return item


@router.post("/directives/{directive_id}/test")
def record_directive_test(directive_id: str, payload: DirectiveTest) -> dict[str, Any]:
    item = _DIRECTIVES.get(directive_id)
    if not item:
        raise HTTPException(status_code=404, detail="Directive not found")
    if payload.sample_size < item["minimum_test_samples"]:
        raise HTTPException(status_code=422, detail=f"At least {item['minimum_test_samples']} test samples are required")
    passed = (
        payload.candidate_metric > payload.baseline_metric
        if payload.metric_direction == "higher_is_better"
        else payload.candidate_metric < payload.baseline_metric
    )
    result = {
        **payload.model_dump(), "passed": passed,
        "evaluated_at": _now(),
        "interpretation": "Candidate outperformed baseline on the declared metric." if passed else "Candidate did not outperform baseline; do not promote.",
    }
    item["test_result"] = result
    item["status"] = "TEST_PASSED_AWAITING_OWNER_APPROVAL" if passed else "TEST_FAILED_NOT_ACTIVE"
    return item


@router.post("/directives/{directive_id}/approve")
def approve_directive(directive_id: str) -> dict[str, Any]:
    item = _DIRECTIVES.get(directive_id)
    if not item:
        raise HTTPException(status_code=404, detail="Directive not found")
    if item["status"] != "TEST_PASSED_AWAITING_OWNER_APPROVAL":
        raise HTTPException(status_code=409, detail="Only a directive with a passing recorded test can be approved")
    item["status"] = "APPROVED_FOR_IMPLEMENTATION"
    item["approved_at"] = _now()
    item["implementation_note"] = "Approval is recorded; deployment/model mutation must be performed by the controlled release pipeline."
    return item


@router.post("/video/sessions")
def create_blind_video_session(payload: BlindSessionCreate) -> dict[str, Any]:
    if not payload.rights_confirmed:
        raise HTTPException(status_code=403, detail="Confirm that the footage is licensed for the intended internal analysis")
    if not payload.result_blindness_confirmed:
        raise HTTPException(status_code=422, detail="Footage must be screened for scoreboards, final scores, winner labels, result-bearing overlays and metadata")
    if payload.home_team.casefold() == payload.away_team.casefold():
        raise HTTPException(status_code=422, detail="Home and away teams must be different")
    session_id = str(uuid4())
    item = {
        "session_id": session_id, **payload.model_dump(),
        "created_at": _now(), "status": "AWAITING_BLIND_PREDICTION",
        "prediction": None, "outcome": None, "evaluation": None,
    }
    _SESSIONS[session_id] = item
    return {
        "session_id": session_id, "event_id": item["event_id"],
        "status": item["status"], "outcome_visible": False,
        "policy": "Prediction must be recorded and locked before outcome reveal.",
    }


@router.post("/video/sessions/{session_id}/prediction")
def lock_blind_prediction(session_id: str, payload: BlindPrediction) -> dict[str, Any]:
    item = _SESSIONS.get(session_id)
    if not item:
        raise HTTPException(status_code=404, detail="Blind video session not found")
    if item["prediction"] is not None:
        raise HTTPException(status_code=409, detail="Prediction is already locked and cannot be overwritten")
    if payload.model_version != item["model_version"]:
        raise HTTPException(status_code=422, detail="Prediction model version must match the session's registered version")
    locked = {"prediction_id": str(uuid4()), **payload.model_dump(), "locked_at": _now(), "immutable": True}
    item["prediction"] = locked
    item["status"] = "PREDICTION_LOCKED_AWAITING_OUTCOME"
    return {"session_id": session_id, "status": item["status"], "prediction": locked, "outcome_visible": False}


@router.post("/video/sessions/{session_id}/reveal-outcome")
def reveal_outcome_and_evaluate(session_id: str, payload: OutcomeReveal) -> dict[str, Any]:
    item = _SESSIONS.get(session_id)
    if not item:
        raise HTTPException(status_code=404, detail="Blind video session not found")
    if item["prediction"] is None:
        raise HTTPException(status_code=409, detail="A blind prediction must be locked before outcome reveal")
    if item["outcome"] is not None:
        raise HTTPException(status_code=409, detail="Outcome has already been revealed")
    if payload.outcome_observed_at < item["prediction"]["locked_at"]:
        raise HTTPException(status_code=422, detail="Outcome timestamp cannot precede the locked prediction")
    item["outcome"] = {**payload.model_dump(), "revealed_at": _now()}
    selected = item["prediction"]["selection"].casefold()
    winner = payload.winning_side.casefold()
    hit = selected == winner
    item["evaluation"] = {
        "prediction_id": item["prediction"]["prediction_id"],
        "correct": hit,
        "score_total": payload.final_home_score + payload.final_away_score,
        "evaluated_at": _now(),
        "warning": "This is a basic exact-side evaluation; richer market/prop metrics require a typed selection schema.",
    }
    item["status"] = "EVALUATED"
    return {
        "session_id": session_id, "status": item["status"],
        "prediction": item["prediction"], "evaluation": item["evaluation"],
        "outcome": item["outcome"],
    }


@router.get("/video/sessions/{session_id}")
def get_blind_video_session(session_id: str) -> dict[str, Any]:
    item = _SESSIONS.get(session_id)
    if not item:
        raise HTTPException(status_code=404, detail="Blind video session not found")
    # Do not expose outcome fields through the prediction-facing/session-read endpoint.
    return {
        "session_id": item["session_id"], "event_id": item["event_id"],
        "sport": item["sport"], "league": item["league"],
        "home_team": item["home_team"], "away_team": item["away_team"],
        "footage_source": item["footage_source"], "model_version": item["model_version"],
        "status": item["status"], "prediction": item["prediction"],
        "outcome_visible": False if item["outcome"] is None else "REVEALED_TO_EVALUATOR",
        "evaluation": item["evaluation"],
    }
