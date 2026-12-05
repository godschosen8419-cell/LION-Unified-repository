"""Comparative sports reasoning engines for LION.

Engines expose distinct lenses over the same verified observations. They do not
invent missing inputs, diagnose athlete health, or treat fatigue proxies as fact.
"""
from __future__ import annotations

from datetime import datetime, timezone
from math import exp
from typing import Any, Optional
from fastapi import APIRouter
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/v1/sports/engines", tags=["comparative-sports-engines"])

ENGINE_CATALOG: list[dict[str, Any]] = [
 {"engine_id":"STATISTICAL_ENGINE","purpose":"Descriptive rates, baselines, variance, sample size and opponent-adjusted comparisons.","needs":["team/player statistics","minutes or possessions","opponent strength","sample window"]},
 {"engine_id":"PROBABILISTIC_ENGINE","purpose":"Probability estimates, Bayesian evidence updates and uncertainty.","needs":["prior probability or baseline","likelihood/evidence inputs","sample size","validated model parameters"]},
 {"engine_id":"TACTICAL_MATCHUP_ENGINE","purpose":"Style, scheme, lineup, role and opponent matchup analysis.","needs":["lineups","positions/roles","play-by-play or tracking indicators","opponent tendencies"]},
 {"engine_id":"GAME_STATE_ENGINE","purpose":"Score/clock/period/possession leverage, pace and tactical state changes.","needs":["verified score","clock/period","possession/state","event feed timestamps"]},
 {"engine_id":"ATHLETE_WORKLOAD_ENGINE","purpose":"Observable workload and fatigue-risk proxies, not medical diagnosis or certainty about subjective tiredness.","needs":["minutes played","time on court/field","substitution/rest intervals","recent workload","pace or movement trends when available"]},
 {"engine_id":"ENVIRONMENT_ENGINE","purpose":"Weather, surface, venue, altitude, travel and rest context.","needs":["venue","weather observation/forecast","surface","travel/rest schedule"]},
 {"engine_id":"MARKET_MOVEMENT_ENGINE","purpose":"Optional external line/market movement, movement velocity, source disagreement and benchmark comparison; LION forecasts independently.","needs":["timestamped like-for-like market observations when available","source identity and market unit","optional external probability benchmark"]},
 {"engine_id":"HUMAN_CONTEXT_ENGINE","purpose":"Situational reasoning about roles, pressure, decision patterns and observable behavior without mind-reading.","needs":["verified substitutions","coaching decisions","observable actions","game context","repeated evidence"]},
 {"engine_id":"ADVERSARIAL_REVIEW_ENGINE","purpose":"Challenge assumptions, find counter-evidence, data leakage, source conflicts and alternative explanations.","needs":["all engine inputs and outputs","source provenance","known limitations"]},
]

class PlayerWorkload(BaseModel):
 player_id: str
 minutes_played: Optional[float] = Field(default=None, ge=0, le=90)
 elapsed_game_minutes: Optional[float] = Field(default=None, gt=0, le=240)
 recent_minutes_7d: Optional[float] = Field(default=None, ge=0, le=1000)
 rest_days: Optional[float] = Field(default=None, ge=0, le=30)
 minutes_since_last_substitution: Optional[float] = Field(default=None, ge=0, le=240)
 observed_pace_early: Optional[float] = Field(default=None, ge=0)
 observed_pace_recent: Optional[float] = Field(default=None, ge=0)
 tracking_load_early: Optional[float] = Field(default=None, ge=0)
 tracking_load_recent: Optional[float] = Field(default=None, ge=0)
 sport: str

class ComparativeAnalysisInput(BaseModel):
 sport: str
 event_id: str
 observed_at: Optional[str] = None
 score_for: Optional[float] = None
 score_against: Optional[float] = None
 period: Optional[str] = None
 clock: Optional[str] = None
 team_stats: dict[str, float] = Field(default_factory=dict)
 opponent_stats: dict[str, float] = Field(default_factory=dict)
 player_workloads: list[PlayerWorkload] = Field(default_factory=list)
 odds_decimal: Optional[float] = Field(default=None, gt=1)
 model_probability: Optional[float] = Field(default=None, gt=0, lt=1)
 context: dict[str, Any] = Field(default_factory=dict)

def _ratio(a: Optional[float], b: Optional[float]) -> Optional[float]:
 if a is None or b is None or b == 0: return None
 return a / b

def _workload_assessment(p: PlayerWorkload) -> dict[str, Any]:
 signals: list[str] = []
 scores: list[float] = []
 if p.elapsed_game_minutes and p.minutes_played is not None:
  share = min(1.0, p.minutes_played / p.elapsed_game_minutes)
  scores.append(share)
  signals.append(f"Played {p.minutes_played:g} of {p.elapsed_game_minutes:g} elapsed game minutes ({share:.0%} exposure).")
 if p.minutes_since_last_substitution is not None:
  # Sport-agnostic exposure is descriptive only; no universal danger threshold.
  signals.append(f"{p.minutes_since_last_substitution:g} minutes since last recorded substitution.")
 if p.recent_minutes_7d is not None:
  signals.append(f"{p.recent_minutes_7d:g} minutes across the previous seven days.")
 if p.rest_days is not None:
  signals.append(f"{p.rest_days:g} rest days before this event.")
 pace_drop = None
 if p.observed_pace_early is not None and p.observed_pace_recent is not None and p.observed_pace_early > 0:
  pace_drop = (p.observed_pace_early-p.observed_pace_recent)/p.observed_pace_early
  signals.append(f"Observed pace change from early to recent segment: {pace_drop:+.1%}.")
 load_change = None
 if p.tracking_load_early is not None and p.tracking_load_recent is not None and p.tracking_load_early > 0:
  load_change = (p.tracking_load_recent-p.tracking_load_early)/p.tracking_load_early
  signals.append(f"Tracking-load change from early to recent segment: {load_change:+.1%}.")
 status = "INSUFFICIENT_OBSERVATIONS"
 if len(signals) >= 2: status = "WORKLOAD_CONTEXT_AVAILABLE"
 if pace_drop is not None and pace_drop >= 0.15: status = "POSSIBLE_OUTPUT_DECLINE_REQUIRES_CONTEXT"
 if load_change is not None and load_change <= -0.15: status = "POSSIBLE_ACTIVITY_DECLINE_REQUIRES_CONTEXT"
 return {
  "player_id":p.player_id, "status":status, "signals":signals,
  "pace_change_fraction":pace_drop, "tracking_load_change_fraction":load_change,
  "interpretation":"These are workload/performance proxies, not proof the athlete feels winded, is injured, or is medically fatigued. Check substitutions, role, tactics, score state, opponent pressure, tracking quality and source freshness.",
  "confidence":"LOW" if len(signals)<3 else "CONTEXT_DEPENDENT",
 }

def analyze_engines(data: ComparativeAnalysisInput) -> dict[str, Any]:
 now=datetime.now(timezone.utc).isoformat()
 team_keys=sorted(set(data.team_stats)&set(data.opponent_stats))
 comparisons={k:{"team":data.team_stats[k],"opponent":data.opponent_stats[k],"difference":data.team_stats[k]-data.opponent_stats[k]} for k in team_keys}
 implied=(1/data.odds_decimal) if data.odds_decimal else None
 edge=(data.model_probability-implied) if data.model_probability is not None and implied is not None else None
 market_context=data.context.get("market_movement_summary") if isinstance(data.context, dict) else None
 workload=[_workload_assessment(p) for p in data.player_workloads]
 engines=[
  {"engine_id":"STATISTICAL_ENGINE","status":"PARTIAL" if comparisons else "BLOCKED_MISSING_INPUTS","findings":{"matched_stat_comparisons":comparisons},"missing":["sport-specific denominators and opponent-adjusted baselines are needed for fair comparisons"]},
  {"engine_id":"PROBABILISTIC_ENGINE","status":"INPUTS_AVAILABLE" if data.model_probability is not None else "BLOCKED_MISSING_MODEL","findings":{"supplied_probability":data.model_probability},"missing":[] if data.model_probability is not None else ["validated sport/market model and training history"]},
  {"engine_id":"TACTICAL_MATCHUP_ENGINE","status":"CONTEXT_ONLY" if data.context else "BLOCKED_MISSING_INPUTS","findings":{"supplied_context":data.context},"missing":["lineup, role, scheme and play-level data where absent"]},
  {"engine_id":"GAME_STATE_ENGINE","status":"PARTIAL" if data.score_for is not None and data.score_against is not None else "BLOCKED_MISSING_INPUTS","findings":{"score_for":data.score_for,"score_against":data.score_against,"period":data.period,"clock":data.clock},"missing":["verified clock/possession and event state where absent"]},
  {"engine_id":"ATHLETE_WORKLOAD_ENGINE","status":"PARTIAL" if workload else "BLOCKED_MISSING_INPUTS","findings":{"players":workload},"missing":[] if workload else ["player workload/substitution/tracking observations"]},
  {"engine_id":"ENVIRONMENT_ENGINE","status":"CONTEXT_ONLY" if any(k in data.context for k in ["weather","venue","surface","travel","altitude"]) else "BLOCKED_MISSING_INPUTS","findings":{k:data.context[k] for k in ["weather","venue","surface","travel","altitude"] if k in data.context},"missing":["verified weather, venue, surface and travel data"]},
  {"engine_id":"MARKET_MOVEMENT_ENGINE","status":"OPTIONAL_BENCHMARK_AVAILABLE" if market_context or implied is not None else "OPTIONAL_BENCHMARK_NOT_SUPPLIED","findings":{"market_movement_summary":market_context,"optional_reference_price_supplied":data.odds_decimal is not None,"optional_reference_implied_probability":implied,"independent_model_probability":data.model_probability,"optional_comparison_edge":edge},"missing":[] if market_context or implied is not None else ["No external market benchmark supplied; independent LION analysis continues normally"]},
  {"engine_id":"HUMAN_CONTEXT_ENGINE","status":"CONTEXT_ONLY" if data.context else "BLOCKED_MISSING_INPUTS","findings":{"observable_context":data.context},"missing":["repeated, sourced behavioral/tactical observations; internal mental state cannot be inferred"]},
  {"engine_id":"ADVERSARIAL_REVIEW_ENGINE","status":"REVIEW_REQUIRED","findings":{"input_completeness":"Only supplied fields were assessed.","warnings":["No independent sources were queried by this analysis call.","Engine agreement is not proof of correctness.","Missing data was not imputed."]},"missing":["independent provider cross-check and historical backtest"]},
 ]
 return {
  "event_id":data.event_id,"sport":data.sport,"analysis_timestamp":now,"source_observed_at":data.observed_at,
  "engine_count":len(engines),"engines":engines,
  "comparison_summary":{"matched_statistics":len(comparisons),"workload_profiles":len(workload),"optional_market_comparison_edge":edge,"market_benchmark_required":False},
  "overall_verdict":"NO_VERIFIED_PICK_IN_THIS_ANALYSIS",
  "reason":"This endpoint compares analytical lenses using only supplied inputs. It does not yet fetch source feeds, run trained sport-specific models or independently validate a betting edge.",
 }

@router.get("/catalog")
def engine_catalog() -> dict[str, Any]:
 return {"status":"ENGINE_CATALOG_DEFINED","engines":ENGINE_CATALOG,"design_rule":"Run distinct engines on the same versioned evidence; compare agreement, disagreement, missing inputs and calibrated historical performance. Never use majority vote as a substitute for validation."}

@router.post("/compare")
def compare_engines(payload: ComparativeAnalysisInput) -> dict[str, Any]:
 return analyze_engines(payload)


# Perspective-taking framework: multiple independent analytical lenses over
# explicitly supplied facts. This structures reasoning; it does not invent
# evidence or substitute for a trained model / language reasoning worker.
PERSPECTIVE_LENSES = [
 {"lens":"BASE_RATE","question":"What usually happens in comparable situations, using an appropriate sample and opponent-adjusted baseline?","checks":["sample size","selection bias","league and season context","regression to mean"]},
 {"lens":"CAUSAL","question":"Which factors plausibly drive the observed result, and which are merely correlated?","checks":["confounders","causal mechanism","reverse causality","alternative causes"]},
 {"lens":"OPPOSING_CASE","question":"If the current favorite assessment is wrong, what is the strongest evidence-based explanation?","checks":["counter-evidence","matchup weakness","fragile assumptions","missing information"]},
 {"lens":"TEMPORAL","question":"How has the situation changed over time, and is the recent trend meaningful or noise?","checks":["short vs long window","recency bias","trend stability","change points"]},
 {"lens":"MATCHUP_AND_TACTICAL","question":"How do styles, roles, lineups and tactical choices interact?","checks":["role fit","scheme interaction","substitution options","coach adjustments"]},
 {"lens":"WORKLOAD_AND_HUMAN","question":"What observable workload, rest and performance signals exist, and what other explanations fit them?","checks":["minutes and exposure","rest and travel","pace/tracking change","role and game-state effects","no mind-reading"]},
 {"lens":"GAME_STATE","question":"How do score, clock, possession and incentives change the likely next events?","checks":["score/time leverage","pace changes","foul/penalty state","late-game tactics"]},
 {"lens":"MARKET_MOVEMENT","question":"What is changing in external market lines or reference prices, how quickly, and where does that differ from LION’s independent assessment?","checks":["timestamped line movement","movement velocity","source disagreement","optional price/implied-probability comparison","market reaction versus independently verified game information"]},
 {"lens":"COUNTERFACTUAL","question":"What would need to be different for the opposite outcome to become more likely?","checks":["key assumptions","sensitivity to inputs","injury/lineup changes","thresholds that reverse the conclusion"]},
 {"lens":"DATA_QUALITY","question":"Could source errors, stale observations, measurement differences or missing data explain this conclusion?","checks":["source independence","timestamp freshness","identity matching","missingness","measurement reliability"]},
]

class PerspectiveInput(BaseModel):
 sport: str
 event_id: str
 market: str
 question: str = "Assess the strongest available conclusion."
 verified_facts: list[str] = Field(default_factory=list)
 uncertain_observations: list[str] = Field(default_factory=list)
 alternative_hypotheses: list[str] = Field(default_factory=list)
 assumptions: list[str] = Field(default_factory=list)
 missing_information: list[str] = Field(default_factory=list)
 candidate_conclusion: Optional[str] = None

@router.get("/perspectives")
def list_reasoning_perspectives() -> dict[str, Any]:
 return {"status":"PERSPECTIVE_FRAMEWORK_DEFINED","lenses":PERSPECTIVE_LENSES,"rule":"Every lens must distinguish evidence from assumptions and identify what would change its conclusion."}

@router.post("/perspectives/analyze")
def analyze_from_multiple_perspectives(payload: PerspectiveInput) -> dict[str, Any]:
 evidence = {
  "verified_facts":payload.verified_facts,
  "uncertain_observations":payload.uncertain_observations,
  "alternative_hypotheses":payload.alternative_hypotheses,
  "assumptions":payload.assumptions,
  "missing_information":payload.missing_information,
 }
 results=[]
 for lens in PERSPECTIVE_LENSES:
  results.append({
   "lens":lens["lens"],
   "analytical_question":lens["question"],
   "checks_to_perform":lens["checks"],
   "available_evidence":evidence,
   "assessment_status":"EVIDENCE_REQUIRES_AGENT_ANALYSIS" if payload.verified_facts or payload.uncertain_observations else "INSUFFICIENT_EVIDENCE",
   "required_output":["reasoning","supporting_facts","counter_evidence","assumptions","uncertainty","what_would_change_conclusion"],
  })
 return {
  "event_id":payload.event_id,"sport":payload.sport,"market":payload.market,
  "question":payload.question,"candidate_conclusion":payload.candidate_conclusion,
  "perspective_count":len(results),"perspectives":results,
  "synthesis_protocol":{
   "step_1":"Analyze the same evidence independently through every lens.",
   "step_2":"Compare agreement and disagreement; do not use majority vote as proof.",
   "step_3":"Test alternative hypotheses and counterfactuals against sourced facts.",
   "step_4":"Identify missing evidence and sensitivity to assumptions.",
   "step_5":"Produce a calibrated conclusion or NO_BET; retain the dissenting view.",
   "step_6":"Send the complete evidence and dissent to Father Core for the final decision."
  },
  "status":"PERSPECTIVE_ANALYSIS_FRAMEWORK_READY",
  "limitation":"This endpoint supplies structured analytical lenses and input evidence to the agent workflow. It does not itself retrieve data or generate a trained model forecast."
 }
