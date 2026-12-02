"""Player-level live and historical performance intelligence for LION.

Analyzes sourced player observations by game phase, role, opponent and prior
head-to-head context. Workload/output changes are observable proxies, not
medical diagnoses or certainty about an athlete's subjective fatigue.
"""
from __future__ import annotations
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/v1/sports/players", tags=["player-performance-intelligence"])
_PLAYER_RECORDS: list[dict[str,Any]] = []
_MAX_RECORDS = 100000

class PlayerObservation(BaseModel):
 player_id: str
 player_name: str
 team: str
 opponent: str
 event_id: str
 event_date: str
 season: Optional[str] = None
 sport: str
 league: str
 role_or_position: Optional[str] = None
 phase: str
 period: Optional[str] = None
 clock: Optional[str] = None
 minutes_played_cumulative: Optional[float] = Field(default=None, ge=0)
 minutes_in_segment: Optional[float] = Field(default=None, ge=0)
 rest_days_before_game: Optional[float] = Field(default=None, ge=0)
 workload_last_7_days_minutes: Optional[float] = Field(default=None, ge=0)
 workload_last_14_days_minutes: Optional[float] = Field(default=None, ge=0)
 performance_metrics: dict[str,float] = Field(default_factory=dict)
 opportunities: dict[str,float] = Field(default_factory=dict)
 opponent_pressure_or_matchup: Optional[dict[str,Any]] = None
 tracking_metrics: dict[str,float] = Field(default_factory=dict)
 availability_status: Optional[str] = None
 source_name: str
 source_url: str
 source_observed_at: str

class PlayerProfileQuery(BaseModel):
 player_id: str
 min_sample: int = Field(default=3, ge=1, le=500)
 opponent: Optional[str] = None
 season: Optional[str] = None

class PlayerMatchupQuery(BaseModel):
 player_a_id: str
 player_b_id: str
 event_id: Optional[str] = None
 min_sample: int = Field(default=3, ge=1, le=500)
 context: Optional[dict[str,Any]] = None

class PlayerCompareInput(BaseModel):
 player_id: str
 opponent: str
 current_event_id: Optional[str] = None
 current_metrics: dict[str,float] = Field(default_factory=dict)
 current_opportunities: dict[str,float] = Field(default_factory=dict)
 current_minutes: Optional[float] = Field(default=None, ge=0)
 current_phase: Optional[str] = None

def _mean(values: list[float]) -> Optional[float]:
 return round(sum(values)/len(values),4) if values else None

def _summarize(rows: list[dict[str,Any]]) -> dict[str,Any]:
 if not rows: return {"sample_size":0}
 metric_names=set().union(*(x.get("performance_metrics",{}).keys() for x in rows))
 metrics={}
 for name in sorted(metric_names):
  vals=[x["performance_metrics"][name] for x in rows if name in x.get("performance_metrics",{})]
  metrics[name]={"mean":_mean(vals),"sample_size":len(vals)}
 opportunity_names=set().union(*(x.get("opportunities",{}).keys() for x in rows))
 rates={}
 for name in sorted(opportunity_names):
  totals=sum(x.get("opportunities",{}).get(name,0) for x in rows)
  made=sum(x.get("performance_metrics",{}).get(name,0) for x in rows)
  rates[name]={"events":made,"opportunities":totals,"rate":round(made/totals,4) if totals else None}
 mins=[x["minutes_played_cumulative"] for x in rows if x.get("minutes_played_cumulative") is not None]
 return {
  "sample_size":len(rows),"metrics":metrics,"opportunity_rates":rates,
  "average_cumulative_minutes":_mean(mins),
  "events_with_tracking":sum(bool(x.get("tracking_metrics")) for x in rows),
  "opponent_context_available":sum(bool(x.get("opponent_pressure_or_matchup")) for x in rows),
 }

def _player_rows(player_id: str) -> list[dict[str,Any]]:
 return [x for x in _PLAYER_RECORDS if x["player_id"]==player_id]

def _phase(rows: list[dict[str,Any]], label: str) -> list[dict[str,Any]]:
 return [x for x in rows if (x.get("phase") or "").lower()==label.lower() or (x.get("period") or "").lower()==label.lower()]

def _workload(rows: list[dict[str,Any]]) -> dict[str,Any]:
 if not rows: return {"status":"NO_WORKLOAD_DATA"}
 ordered=sorted(rows,key=lambda x:(x.get("event_date",""),x.get("phase","")))
 last=ordered[-1]
 metrics=last.get("tracking_metrics",{})
 comparisons={}
 # Compare within-game phase observations when both exist.
 first=next((x for x in ordered if x["event_id"]==last["event_id"] and x.get("phase","").lower() in ("first_half","first_quarter","q1")),None)
 if first:
  for k,v in metrics.items():
   old=first.get("tracking_metrics",{}).get(k)
   if old is not None and old!=0:
    comparisons[k]={"early":old,"recent":v,"change_fraction":round((v-old)/abs(old),4)}
 return {
  "status":"OBSERVABLE_WORKLOAD_CONTEXT",
  "minutes_played_cumulative":last.get("minutes_played_cumulative"),
  "minutes_in_segment":last.get("minutes_in_segment"),
  "rest_days_before_game":last.get("rest_days_before_game"),
  "workload_last_7_days_minutes":last.get("workload_last_7_days_minutes"),
  "workload_last_14_days_minutes":last.get("workload_last_14_days_minutes"),
  "within_game_tracking_changes":comparisons,
  "interpretation":"Workload and tracking indicators can suggest increased exposure or output changes. They cannot establish that a player is winded, poorly conditioned, injured or medically unfit. Check role, tactics, opponent pressure, score, substitutions and tracking coverage.",
 }

@router.post("/observations")
def ingest_player_observation(obs: PlayerObservation) -> dict[str,Any]:
 if len(_PLAYER_RECORDS)>=_MAX_RECORDS:
  raise HTTPException(status_code=507,detail="Temporary player observation capacity reached; connect persistent storage.")
 row=obs.model_dump()
 row["ingested_at"]=datetime.now(timezone.utc).isoformat()
 _PLAYER_RECORDS.append(row)
 return {"status":"PLAYER_OBSERVATION_RECORDED","player_id":obs.player_id,"player_name":obs.player_name,"records":len(_PLAYER_RECORDS)}

@router.post("/profile")
def player_profile(q: PlayerProfileQuery) -> dict[str,Any]:
 rows=_player_rows(q.player_id)
 if q.opponent: rows=[x for x in rows if x["opponent"].lower()==q.opponent.lower()]
 if q.season: rows=[x for x in rows if x.get("season")==q.season]
 if not rows: return {"status":"NO_RECORDED_PLAYER_HISTORY","player_id":q.player_id,"message":"No sourced observations; do not invent player trends."}
 phases={}
 for phase in sorted({x.get("phase","unknown") for x in rows}):
  subset=_phase(rows,phase)
  if len(subset)>=q.min_sample: phases[phase]=_summarize(subset)
 opponents={}
 for opponent in sorted({x["opponent"] for x in rows}):
  subset=[x for x in rows if x["opponent"]==opponent]
  if len(subset)>=q.min_sample: opponents[opponent]=_summarize(subset)
 return {
  "status":"PLAYER_HISTORICAL_PROFILE","player_id":q.player_id,"player_name":rows[-1]["player_name"],
  "sport":rows[-1]["sport"],"league":rows[-1]["league"],"role":rows[-1].get("role_or_position"),
  "game_count":len(set(x["event_id"] for x in rows)),"observation_count":len(rows),
  "overall":_summarize(rows),"by_phase":phases,"by_opponent":opponents,
  "workload_assessment":_workload(rows),
  "limitations":["Coverage reflects only supplied sourced records.","Compare like roles and opportunity volume.","Historical performance against one opponent may have small-sample bias.","Tracking data may be unavailable or inconsistent across venues."]
 }

@router.post("/compare")
def compare_players(q: PlayerMatchupQuery) -> dict[str,Any]:
 a=_player_rows(q.player_a_id); b=_player_rows(q.player_b_id)
 if q.event_id:
  a=[x for x in a if x["event_id"]==q.event_id]
  b=[x for x in b if x["event_id"]==q.event_id]
 if not a or not b:
  return {"status":"INSUFFICIENT_PLAYER_DATA","player_a_records":len(a),"player_b_records":len(b)}
 return {
  "status":"PLAYER_MATCHUP_COMPARISON",
  "player_a":{"id":q.player_a_id,"name":a[-1]["player_name"],"team":a[-1]["team"],"profile":_summarize(a),"workload":_workload(a)},
  "player_b":{"id":q.player_b_id,"name":b[-1]["player_name"],"team":b[-1]["team"],"profile":_summarize(b),"workload":_workload(b)},
  "matchup_context":q.context,
  "comparison_rule":"Normalize by role, minutes, possessions and opportunities. Compare only equivalent metrics and explicitly report missing inputs.",
  "forecast_use":"Feed matchup features into sport/role-specific calibrated models. Do not infer the team winner from one player comparison."
 }

@router.post("/versus-opponent")
def compare_player_to_opponent_history(q: PlayerCompareInput) -> dict[str,Any]:
 rows=_player_rows(q.player_id)
 history=[x for x in rows if x["opponent"].lower()==q.opponent.lower() and x["event_id"]!=q.current_event_id]
 all_history=[x for x in rows if x["event_id"]!=q.current_event_id]
 def delta(current, prior):
  result={}
  for k,v in current.items():
   base=prior.get("metrics",{}).get(k,{}).get("mean")
   result[k]={"current":v,"historical_opponent_average":base,"difference":round(v-base,4) if base is not None else None}
  return result
 opp_summary=_summarize(history) if history else {"sample_size":0}
 overall_summary=_summarize(all_history) if all_history else {"sample_size":0}
 return {
  "status":"PLAYER_VS_OPPONENT_HISTORY",
  "player_id":q.player_id,"opponent":q.opponent,
  "current_phase":q.current_phase,"current_minutes":q.current_minutes,
  "versus_this_opponent":{"history":opp_summary,"current_metric_deltas":delta(q.current_metrics,opp_summary)},
  "versus_all_other_opponents":{"history":overall_summary,"current_metric_deltas":delta(q.current_metrics,overall_summary)},
  "interpretation":"Shows whether current output differs from this player's prior performance against this opponent and their broader baseline. Head-to-head samples are descriptive, not automatically predictive.",
  "missing_data":["Prior opponent games may have different teammates, coaches, roles, health and rules context.","Current metrics must be sourced and time-stamped."]
 }

@router.get("/status")
def player_intelligence_status() -> dict[str,Any]:
 return {
  "status":"PLAYER_INTELLIGENCE_ENGINE_READY",
  "temporary_observation_count":len(_PLAYER_RECORDS),
  "persistent_storage_connected":False,
  "coverage_dimensions":["all rostered players with source coverage","role and position","event and phase","minutes and opportunities","performance statistics","player-vs-player matchups","player-vs-opponent history","workload and tracking changes","opponent pressure and scheme context"],
  "quarterback_metrics":["completions","attempts","completion percentage","passing yards","yards per attempt","touchdowns","interceptions","sacks","pressure rate","time to throw","EPA/play","success rate","CPOE when available"],
  "required_next_step":"Connect licensed/public player, play-by-play, roster, injury-status and tracking feeds plus persistent database storage. Coverage and metric definitions vary by sport and provider."
 }
