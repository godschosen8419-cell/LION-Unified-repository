"""Private LION research and blind-video evaluation workspaces.

All routes inherit BERGAN's owner-only middleware. This module records research
and prediction/evaluation workflows; it does not scrape competitor services,
bypass video licensing, or claim to run computer vision without an approved
video adapter. State is in-memory until the durable LION repository is wired.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field

router = APIRouter(prefix="/api/v1/internal-labs", tags=["private-internal-labs"])


@router.get("/ui", response_class=HTMLResponse, include_in_schema=False)
def pregame_lab_ui() -> HTMLResponse:
    """Serve the owner-only browser workspace; BERGAN middleware protects this route."""
    page = Path(__file__).parent / "templates" / "pregame_lab.html"
    return HTMLResponse(page.read_text(encoding="utf-8"))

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


# Pregame-only historical prediction protocol.
# This is deliberately separate from video scouting: the target game's footage is
# never supplied to prediction agents. Prior-game footage may be used only as
# pregame scouting evidence when it was available before the target event.
_PREGAME_SESSIONS: dict[str, dict[str, Any]] = {}


class PregameSessionCreate(StrictModel):
    event_id: str = Field(min_length=1, max_length=160)
    sport: str = Field(min_length=2, max_length=60)
    league: str = Field(min_length=2, max_length=60)
    home_team: str = Field(min_length=1, max_length=120)
    away_team: str = Field(min_length=1, max_length=120)
    scheduled_start_at: datetime
    snapshot_captured_at: datetime
    decision_cutoff_at: datetime
    # A manifest describes the exact pregame evidence available to the bot.
    # Actual result-bearing fields are not accepted in this manifest.
    pregame_evidence_manifest: list[dict[str, str]] = Field(min_length=1, max_length=500)
    snapshot_sha256: str = Field(pattern=r"^[a-fA-F0-9]{64}$")
    model_version: str = Field(min_length=1, max_length=80)
    target_game_footage_exposed: bool = False
    outcome_blindness_confirmed: bool


class PregamePrediction(StrictModel):
    selection: str = Field(min_length=1, max_length=300)
    rationale: str = Field(min_length=10, max_length=5000)
    probability: float = Field(ge=0, le=1)
    model_version: str = Field(min_length=1, max_length=80)
    decision_recorded_at: datetime
    input_manifest_sha256: str = Field(pattern=r"^[a-fA-F0-9]{64}$")


class PregameOutcomeReveal(StrictModel):
    winning_side: str = Field(min_length=1, max_length=120)
    final_home_score: float = Field(ge=0)
    final_away_score: float = Field(ge=0)
    outcome_source: str = Field(min_length=8, max_length=1000)
    outcome_observed_at: datetime


@router.get("/pregame/sessions")
def list_pregame_sessions(limit: int = 100) -> dict[str, Any]:
    if not 1 <= limit <= 500:
        raise HTTPException(status_code=422, detail="limit must be between 1 and 500")
    sessions = sorted(_PREGAME_SESSIONS.values(), key=lambda x: x["created_at"], reverse=True)[:limit]
    return {"sessions": [{
        "session_id": x["session_id"], "event_id": x["event_id"], "sport": x["sport"],
        "league": x["league"], "home_team": x["home_team"], "away_team": x["away_team"],
        "scheduled_start_at": x["scheduled_start_at"], "status": x["status"],
    } for x in sessions], "count": len(sessions), "outcomes_exposed": False}


@router.post("/pregame/sessions")
def create_pregame_session(payload: PregameSessionCreate) -> dict[str, Any]:
    if payload.home_team.casefold() == payload.away_team.casefold():
        raise HTTPException(status_code=422, detail="Home and away teams must be different")
    start = payload.scheduled_start_at
    snapshot = payload.snapshot_captured_at
    cutoff = payload.decision_cutoff_at
    if not (snapshot.tzinfo and cutoff.tzinfo and start.tzinfo):
        raise HTTPException(status_code=422, detail="All event and snapshot timestamps must include a timezone")
    if not snapshot <= cutoff < start:
        raise HTTPException(status_code=422, detail="Evidence snapshot must be captured no later than the decision cutoff, and the cutoff must precede game start")
    if payload.target_game_footage_exposed:
        raise HTTPException(status_code=403, detail="Target-game footage is prohibited in pregame prediction sessions")
    if not payload.outcome_blindness_confirmed:
        raise HTTPException(status_code=422, detail="Confirm that scores, results, recaps, postgame statistics, and outcome-revealing metadata are excluded")
    forbidden_terms = ("target_game_final_score", "target_game_postgame", "target_game_box_score", "target_game_result", "target_game_winner", "target_game_recap", "target_game_highlight")
    for entry in payload.pregame_evidence_manifest:
        field_names = " ".join(entry.keys()).casefold()
        source_desc = " ".join(entry.values()).casefold()
        if any(term in field_names or term in source_desc for term in forbidden_terms):
            raise HTTPException(status_code=422, detail="Target-game result-bearing material is prohibited; prior-game scouting evidence remains allowed")
        available_at = entry.get("available_at")
        if not available_at:
            raise HTTPException(status_code=422, detail="Every evidence source must include its available_at timestamp")
        try:
            source_time = datetime.fromisoformat(available_at.replace("Z", "+00:00"))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="Evidence available_at must be an ISO-8601 timestamp") from exc
        if source_time.tzinfo is None or source_time > snapshot:
            raise HTTPException(status_code=422, detail="Every evidence source must have been available by the captured pregame snapshot")
    session_id = str(uuid4())
    item = {
        "session_id": session_id, **payload.model_dump(mode="json"),
        "status": "AWAITING_PREGAME_PREDICTION",
        "prediction": None, "outcome": None, "evaluation": None,
        "created_at": _now(), "target_game_footage_available_to_agents": False,
        "outcome_available_to_agents_before_lock": False,
    }
    _PREGAME_SESSIONS[session_id] = item
    return {
        "session_id": session_id, "status": item["status"],
        "target_game_footage_available_to_agents": False,
        "outcome_available_to_agents": False,
        "decision_cutoff_at": item["decision_cutoff_at"],
        "snapshot_captured_at": item["snapshot_captured_at"],
        "snapshot_sha256": item["snapshot_sha256"],
        "model_version": item["model_version"],
        "policy": "Pregame snapshot only. Lock the pick before the evaluator receives the outcome.",
    }


@router.post("/pregame/sessions/{session_id}/prediction")
def lock_pregame_prediction(session_id: str, payload: PregamePrediction) -> dict[str, Any]:
    item = _PREGAME_SESSIONS.get(session_id)
    if not item:
        raise HTTPException(status_code=404, detail="Pregame session not found")
    if item["prediction"] is not None:
        raise HTTPException(status_code=409, detail="Prediction is immutable once locked")
    if payload.model_version != item["model_version"]:
        raise HTTPException(status_code=422, detail="Prediction model version does not match the session")
    decision_at = payload.decision_recorded_at
    cutoff = datetime.fromisoformat(item["decision_cutoff_at"])
    start = datetime.fromisoformat(item["scheduled_start_at"])
    if not (decision_at.tzinfo and cutoff.tzinfo and start.tzinfo):
        raise HTTPException(status_code=422, detail="Prediction timestamps must include a timezone")
    snapshot = datetime.fromisoformat(item["snapshot_captured_at"])
    if not (decision_at >= snapshot and decision_at <= cutoff and decision_at < start):
        raise HTTPException(status_code=422, detail="Prediction must be timestamped after the evidence snapshot and at or before the pregame cutoff, before game start")
    if payload.input_manifest_sha256 != item["snapshot_sha256"]:
        raise HTTPException(status_code=422, detail="Prediction input hash does not match the approved pregame snapshot")
    item["prediction"] = {
        "prediction_id": str(uuid4()), **payload.model_dump(mode="json"),
        "locked_at": _now(), "immutable": True,
    }
    item["status"] = "PREDICTION_LOCKED_AWAITING_EVALUATOR"
    return {
        "session_id": session_id, "status": item["status"],
        "prediction": item["prediction"], "outcome_visible": False,
    }


@router.post("/pregame/sessions/{session_id}/reveal-outcome")
def reveal_pregame_outcome(session_id: str, payload: PregameOutcomeReveal) -> dict[str, Any]:
    item = _PREGAME_SESSIONS.get(session_id)
    if not item:
        raise HTTPException(status_code=404, detail="Pregame session not found")
    if item["prediction"] is None:
        raise HTTPException(status_code=409, detail="A locked pregame prediction is required before outcome reveal")
    if item["outcome"] is not None:
        raise HTTPException(status_code=409, detail="Outcome has already been revealed")
    observed = payload.outcome_observed_at
    start = datetime.fromisoformat(item["scheduled_start_at"])
    if not observed.tzinfo or not start.tzinfo or observed < start:
        raise HTTPException(status_code=422, detail="Outcome may only be revealed after the scheduled game start")
    item["outcome"] = {**payload.model_dump(mode="json"), "revealed_at": _now()}
    selected = item["prediction"]["selection"].casefold()
    winner = payload.winning_side.casefold()
    item["evaluation"] = {
        "prediction_id": item["prediction"]["prediction_id"],
        "correct": selected == winner,
        "score_total": payload.final_home_score + payload.final_away_score,
        "evaluated_at": _now(),
        "evaluator_only": True,
    }
    item["status"] = "EVALUATED"
    return {
        "session_id": session_id, "status": item["status"],
        "prediction": item["prediction"], "evaluation": item["evaluation"],
        "outcome": item["outcome"],
        "policy": "Outcome is evaluator-side data; do not feed it back into the locked prediction record.",
    }


@router.get("/pregame/sessions/{session_id}")
def get_pregame_session(session_id: str) -> dict[str, Any]:
    item = _PREGAME_SESSIONS.get(session_id)
    if not item:
        raise HTTPException(status_code=404, detail="Pregame session not found")
    # This read endpoint is safe for prediction agents: it never returns outcome data.
    return {
        key: item[key] for key in (
            "session_id", "event_id", "sport", "league", "home_team", "away_team",
            "scheduled_start_at", "snapshot_captured_at", "decision_cutoff_at",
            "pregame_evidence_manifest", "snapshot_sha256", "model_version",
            "status", "prediction", "target_game_footage_available_to_agents",
            "outcome_available_to_agents_before_lock",
        )
    }
