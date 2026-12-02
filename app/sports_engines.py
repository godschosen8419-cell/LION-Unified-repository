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
 {"engine_id":"MARKET_ENGINE","purpose":"Odds normalization, implied probability, vig, fair price and price-adjusted edge.","needs":["current odds","market type","bookmaker","timestamp","calibrated model probability"]},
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
 workload=[_workload_assessment(p) for p in data.player_workloads]
 engines=[
  {"engine_id":"STATISTICAL_ENGINE","status":"PARTIAL" if comparisons else "BLOCKED_MISSING_INPUTS","findings":{"matched_stat_comparisons":comparisons},"missing":["sport-specific denominators and opponent-adjusted baselines are needed for fair comparisons"]},
  {"engine_id":"PROBABILISTIC_ENGINE","status":"INPUTS_AVAILABLE" if data.model_probability is not None else "BLOCKED_MISSING_MODEL","findings":{"supplied_probability":data.model_probability},"missing":[] if data.model_probability is not None else ["validated sport/market model and training history"]},
  {"engine_id":"TACTICAL_MATCHUP_ENGINE","status":"CONTEXT_ONLY" if data.context else "BLOCKED_MISSING_INPUTS","findings":{"supplied_context":data.context},"missing":["lineup, role, scheme and play-level data where absent"]},
  {"engine_id":"GAME_STATE_ENGINE","status":"PARTIAL" if data.score_for is not None and data.score_against is not None else "BLOCKED_MISSING_INPUTS","findings":{"score_for":data.score_for,"score_against":data.score_against,"period":data.period,"clock":data.clock},"missing":["verified clock/possession and event state where absent"]},
  {"engine_id":"ATHLETE_WORKLOAD_ENGINE","status":"PARTIAL" if workload else "BLOCKED_MISSING_INPUTS","findings":{"players":workload},"missing":[] if workload else ["player workload/substitution/tracking observations"]},
  {"engine_id":"ENVIRONMENT_ENGINE","status":"CONTEXT_ONLY" if any(k in data.context for k in ["weather","venue","surface","travel","altitude"]) else "BLOCKED_MISSING_INPUTS","findings":{k:data.context[k] for k in ["weather","venue","surface","travel","altitude"] if k in data.context},"missing":["verified weather, venue, surface and travel data"]},
  {"engine_id":"MARKET_ENGINE","status":"PARTIAL" if implied is not None else "BLOCKED_MISSING_INPUTS","findings":{"decimal_odds":data.odds_decimal,"raw_implied_probability":implied,"model_probability":data.model_probability,"raw_edge":edge},"missing":["vig removal requires both sides/prices; calibration and market timestamp must be verified"]},
  {"engine_id":"HUMAN_CONTEXT_ENGINE","status":"CONTEXT_ONLY" if data.context else "BLOCKED_MISSING_INPUTS","findings":{"observable_context":data.context},"missing":["repeated, sourced behavioral/tactical observations; internal mental state cannot be inferred"]},
  {"engine_id":"ADVERSARIAL_REVIEW_ENGINE","status":"REVIEW_REQUIRED","findings":{"input_completeness":"Only supplied fields were assessed.","warnings":["No independent sources were queried by this analysis call.","Engine agreement is not proof of correctness.","Missing data was not imputed."]},"missing":["independent provider cross-check and historical backtest"]},
 ]
 return {
  "event_id":data.event_id,"sport":data.sport,"analysis_timestamp":now,"source_observed_at":data.observed_at,
  "engine_count":len(engines),"engines":engines,
  "comparison_summary":{"matched_statistics":len(comparisons),"workload_profiles":len(workload),"raw_market_edge":edge},
  "overall_verdict":"NO_VERIFIED_PICK_IN_THIS_ANALYSIS",
  "reason":"This endpoint compares analytical lenses using only supplied inputs. It does not yet fetch source feeds, run trained sport-specific models or independently validate a betting edge.",
 }

@router.get("/catalog")
def engine_catalog() -> dict[str, Any]:
 return {"status":"ENGINE_CATALOG_DEFINED","engines":ENGINE_CATALOG,"design_rule":"Run distinct engines on the same versioned evidence; compare agreement, disagreement, missing inputs and calibrated historical performance. Never use majority vote as a substitute for validation."}

@router.post("/compare")
def compare_engines(payload: ComparativeAnalysisInput) -> dict[str, Any]:
 return analyze_engines(payload)
