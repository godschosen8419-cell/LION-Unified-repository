"""Shared mission and Father Core decision-support protocol for LION."""
from __future__ import annotations
from datetime import datetime, timezone
from typing import Any, Optional
from fastapi import APIRouter
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/v1/sports/command", tags=["shared-mission"])

TRAINING_MANDATE = {
 "mandate_id": "LION_CONTINUOUS_EVIDENCE_TRAINING_2010_2025",
 "version": "1.0.0",
 "issued_at": "2026-12-03",
 "scope": "All registered LION software modules and agents; NFL historical program is the first shared training track, with reusable evaluation standards for other sports.",
 "mission": "Continuously acquire authorized evidence, learn from chronologically valid historical data, evaluate predictions against untouched outcomes, communicate findings, and improve only through reproducible tests.",
 "global_rules": [
  "No agent may claim training, research, a live connection, or completed work without a recorded run, source lineage, timestamps, and results.",
  "Historical predictors must not receive the target game's final score, post-game statistics, or future-dated information before a prediction is frozen.",
  "Separate data acquisition, feature construction, prediction, outcome evaluation, and model selection.",
  "Use chronological walk-forward validation; preserve a final untouched holdout.",
  "Report coverage, missingness, baselines, calibration, uncertainty, and negative results. Never silently omit difficult games.",
  "Share versioned findings and counter-evidence through SHI-LANG; preserve dissent and verifier vetoes.",
  "AIOE may propose improvements; AIDRA must provide a reviewed patch and regression evidence. No unreviewed self-modifying production code.",
  "Do not place wagers or move money automatically. EIB blocks unsupported recommendations."
 ],
 "assignments": [
  {"module":"BERGAN","work":"Own the canonical work queue, source adapters, game identity mapping, durable run records, source timestamps, and cross-module orchestration.","deliverables":["versioned datasets and hashes","per-run state and logs","provider health probes","persistent agent handoff records"]},
  {"module":"BAI","work":"Build independent sport-specific mathematical models and NFL pregame feature research from prior games only.","deliverables":["baseline and candidate models","feature definitions and lineage","walk-forward probability forecasts","reproducible model artifacts"]},
  {"module":"AIOE","work":"Evaluate feature quality, calibration, drift, error clusters, and model changes without tuning on the final holdout.","deliverables":["out-of-sample diagnostics","ranked improvement proposals","ablation and sensitivity reports"]},
  {"module":"AIDRA","work":"Audit data and code failures, create repair proposals, run regression and leakage tests, and report verified fixes.","deliverables":["failure reports","reviewable patches","test logs and regression evidence"]},
  {"module":"EIB","work":"Enforce evidence, timestamp, holdout, calibration, privacy, and human-review gates across all outputs.","deliverables":["gate decisions","audit trail","explicit block reasons"]},
  {"module":"SHI-LANG","work":"Carry all assignments, datasets, findings, disagreements, model versions, and test evidence between agents in versioned envelopes.","deliverables":["traceable agent messages","acknowledgements","cross-module handoff status"]},
  {"module":"LIVE_OBSERVER","work":"Validate current authorized feeds separately from historical training; never mix post-kickoff observations into pregame forecasts.","deliverables":["timestamped source observations","freshness and provenance checks"]},
  {"module":"ANDROID","work":"Expose actual queue state, run progress, source coverage, model versions, failed checks, and completed reports without labeling planned work as completed.","deliverables":["training status UI","module health UI","auditable run summaries"]}
 ],
 "first_training_track": {
  "sport":"American football",
  "league":"NFL",
  "seasons_inclusive":[2010,2025],
  "markets":["moneyline","spread","total"],
  "protocol":"chronological walk-forward, pregame-only prediction snapshots, outcome join after prediction freeze",
  "historical_plan":"docs/HISTORICAL_BLIND_BACKTEST.md"
 },
 "execution_truth": {
  "directive_published": True,
  "worker_execution_confirmed": False,
  "reason": "This API publishes the system-wide mandate and assignments. It does not itself start independent background model workers. A durable queue, worker processes, data loaders, and run telemetry must be implemented and verified before agents can be reported as actively training."
 }
}

SHARED_DIRECTIVE = {
 "directive_id":"ONE_MISSION_BEST_EVIDENCE",
 "authority":"SYSTEM_WIDE_STANDING_DIRECTIVE",
 "mission":"Every LION agent and analytical engine must learn from verified evidence, prepare thoroughly, share useful findings, help other agents, challenge errors respectfully, and work together toward the most logical and mathematically defensible assessment. Their purpose is to give Father Core the clearest, strongest, most honest pick assessment possible.",
 "agent_obligations":[
  "Gather relevant historical, current, sport-specific and market evidence from authorized sources.",
  "Share data, methods, uncertainty, source timestamps and discoveries with the other agents.",
  "Explain reasoning in plain logic and reproducible mathematics.",
  "Compare conclusions across independent analytical engines; investigate disagreement instead of hiding it.",
  "Challenge unsupported assumptions, confirmation bias, stale data and flawed calculations.",
  "Identify athlete workload and possible fatigue only from observable, timestamped evidence; never claim to know an athlete's internal state.",
  "State what is known, what is inferred, what is uncertain and what remains missing.",
  "Recommend NO_BET when evidence or price is inadequate.",
  "Preserve forecasts before outcomes and learn from both correct and incorrect predictions."
 ],
 "father_core_role":{
  "role":"FINAL_HUMAN_DECISION_AUTHORITY",
  "receives":"Ranked candidate assessments, probabilities, odds, fair prices, uncertainty, source evidence, disagreement, risks and NO_BET alternatives.",
  "authority":"Father Core reviews the evidence and decides whether any pick is selected. Agents advise; they do not override the decision-maker.",
  "guardrails":["No guaranteed wins.","No fabricated certainty.","No automatic wager placement or money movement.","No hiding a verifier veto or material disagreement."]
 }
}

class AgentAssessment(BaseModel):
 agent_id: str
 engine_id: Optional[str] = None
 event_id: str
 market: str
 recommendation: str
 probability: Optional[float] = Field(default=None, ge=0, le=1)
 decimal_odds: Optional[float] = Field(default=None, gt=1)
 verified: bool = False
 source_quality: str = "UNKNOWN"
 uncertainty: Optional[str] = None
 supporting_evidence: list[str] = Field(default_factory=list)
 counter_evidence: list[str] = Field(default_factory=list)
 limitations: list[str] = Field(default_factory=list)
 verifier_veto: bool = False

class FatherCoreReview(BaseModel):
 assessments: list[AgentAssessment] = Field(min_length=1)
 event_id: str
 market: str

@router.get("/directive")
def get_shared_directive() -> dict[str, Any]:
 return {"status":"ACTIVE_DIRECTIVE_DEFINED","issued_at":datetime.now(timezone.utc).isoformat(),**SHARED_DIRECTIVE}

@router.get("/training/mandate")
def get_training_mandate() -> dict[str, Any]:
 return {"status":"MANDATE_PUBLISHED","retrieved_at":datetime.now(timezone.utc).isoformat(),**TRAINING_MANDATE}

@router.post("/father-core/review")
def prepare_father_core_review(payload: FatherCoreReview) -> dict[str, Any]:
 items=[a for a in payload.assessments if a.event_id==payload.event_id and a.market==payload.market]
 if not items:
  return {"status":"BLOCKED","reason":"No assessments matched the requested event and market.","father_core_decision_required":True}
 veto=any(a.verifier_veto for a in items)
 verified=[a for a in items if a.verified and a.probability is not None and a.decimal_odds is not None]
 summaries=[]
 for a in items:
  implied=(1/a.decimal_odds) if a.decimal_odds else None
  edge=(a.probability-implied) if a.probability is not None and implied is not None else None
  summaries.append({
   "agent_id":a.agent_id,"engine_id":a.engine_id,"recommendation":a.recommendation,
   "probability":a.probability,"decimal_odds":a.decimal_odds,
   "raw_implied_probability":implied,"raw_edge":edge,
   "verified":a.verified,"source_quality":a.source_quality,
   "supporting_evidence":a.supporting_evidence,"counter_evidence":a.counter_evidence,
   "uncertainty":a.uncertainty,"limitations":a.limitations,"verifier_veto":a.verifier_veto
  })
 probs=[a.probability for a in verified if a.probability is not None]
 disagreement=(max(probs)-min(probs)) if len(probs)>1 else None
 status="READY_FOR_FATHER_CORE_REVIEW"
 if veto: status="BLOCKED_VERIFIER_VETO"
 elif not verified: status="NO_VERIFIED_CANDIDATE"
 elif disagreement is not None and disagreement>0.15: status="REQUIRES_DISAGREEMENT_REVIEW"
 return {
  "status":status,"event_id":payload.event_id,"market":payload.market,
  "assessment_count":len(items),"verified_assessment_count":len(verified),
  "probability_disagreement_range":disagreement,
  "assessments":summaries,
  "recommendation":"Do not select automatically. Father Core should review evidence, price, uncertainty, counterarguments and any veto. A NO_BET decision remains valid.",
  "father_core_decision_required":True,
  "wager_execution":"NOT_SUPPORTED"
 }
