"""Coach tendency pattern mining and matchup comparison for LION.

Accepts sourced historical play/game observations, builds situational tendency
profiles, and compares opposing coaches. Storage is temporary in-process until
the persistent database adapter is connected. This is evidence-based pattern
analysis, not mind-reading or a guarantee that a coach repeats a call.
"""
from __future__ import annotations
from collections import defaultdict, Counter
from datetime import datetime, timezone
from typing import Any, Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/v1/sports/coaches", tags=["coach-pattern-intelligence"])
_COACH_PLAYS: list[dict[str, Any]] = []
_MAX_RECORDS = 50000

class CoachPlayObservation(BaseModel):
 coach_id: str
 coach_name: str
 team: str
 opponent: str
 event_id: str
 event_date: str
 season: Optional[str] = None
 sport: str = "american_football"
 phase: str
 quarter: Optional[int] = Field(default=None, ge=1, le=5)
 seconds_remaining: Optional[int] = Field(default=None, ge=0, le=900)
 score_margin: Optional[int] = None
 down: Optional[int] = Field(default=None, ge=1, le=4)
 distance: Optional[float] = Field(default=None, gt=0)
 yard_line: Optional[int] = Field(default=None, ge=1, le=99)
 offensive_personnel: Optional[str] = None
 defensive_front: Optional[str] = None
 coverage: Optional[str] = None
 play_call: str
 play_family: str
 yards_gained: Optional[float] = None
 success: Optional[bool] = None
 epa: Optional[float] = None
 touchdown: bool = False
 turnover: bool = False
 timeout_used: bool = False
 challenge_used: bool = False
 fourth_down_decision: Optional[str] = None
 source_name: str
 source_url: str
 source_observed_at: str

class CoachPatternQuery(BaseModel):
 coach_id: str
 min_sample: int = Field(default=5, ge=1, le=1000)
 opponent: Optional[str] = None
 phase: Optional[str] = None

class CoachMatchupQuery(BaseModel):
 coach_a_id: str
 coach_b_id: str
 min_sample: int = Field(default=5, ge=1, le=1000)
 context: Optional[dict[str, Any]] = None

def _situation(p: dict[str,Any]) -> str:
 d=p.get("down"); dist=p.get("distance")
 if d is None: return p.get("phase","unknown")
 if d==1: return "1st_down"
 if d==2: return "2nd_short" if dist is not None and dist<=3 else "2nd_long" if dist is not None and dist>=7 else "2nd_medium"
 if d==3: return "3rd_short" if dist is not None and dist<=2 else "3rd_long" if dist is not None and dist>=7 else "3rd_medium"
 return "4th_down"

def _phase_bucket(p: dict[str,Any]) -> str:
 q=p.get("quarter"); sec=p.get("seconds_remaining")
 if p.get("phase","").lower()=="halftime": return "halftime"
 if q is None: return p.get("phase","unknown").lower()
 if q<=2: return "first_half"
 if q==3: return "third_quarter"
 if q>=4 and sec is not None and sec<=120: return "final_2_minutes"
 if q>=4: return "fourth_quarter"
 return "late_overtime"

def _metrics(rows: list[dict[str,Any]]) -> dict[str,Any]:
 if not rows: return {"sample_size":0}
 n=len(rows); calls=Counter(x["play_family"] for x in rows)
 valid_success=[x["success"] for x in rows if x.get("success") is not None]
 epa=[x["epa"] for x in rows if x.get("epa") is not None]
 yards=[x["yards_gained"] for x in rows if x.get("yards_gained") is not None]
 return {
  "sample_size":n,
  "play_family_counts":dict(calls),
  "play_family_rates":{k:round(v/n,4) for k,v in calls.items()},
  "success_rate":round(sum(valid_success)/len(valid_success),4) if valid_success else None,
  "success_sample_size":len(valid_success),
  "epa_per_play":round(sum(epa)/len(epa),4) if epa else None,
  "epa_sample_size":len(epa),
  "yards_per_play":round(sum(yards)/len(yards),3) if yards else None,
  "touchdown_rate":round(sum(x.get("touchdown",False) for x in rows)/n,4),
  "turnover_rate":round(sum(x.get("turnover",False) for x in rows)/n,4),
  "timeout_rate":round(sum(x.get("timeout_used",False) for x in rows)/n,4),
  "fourth_down_decisions":dict(Counter(x["fourth_down_decision"] for x in rows if x.get("fourth_down_decision"))),
 }

def _coach_rows(coach_id: str) -> list[dict[str,Any]]:
 return [x for x in _COACH_PLAYS if x["coach_id"]==coach_id]

def _pattern(rows: list[dict[str,Any]], min_sample: int) -> dict[str,Any]:
 by_situation=defaultdict(list); by_phase=defaultdict(list); by_score=defaultdict(list)
 by_down=defaultdict(list); by_opponent=defaultdict(list)
 for p in rows:
  by_situation[_situation(p)].append(p); by_phase[_phase_bucket(p)].append(p)
  margin=p.get("score_margin")
  score_state="leading" if margin is not None and margin>0 else "trailing" if margin is not None and margin<0 else "tied_or_unknown"
  by_score[score_state].append(p)
  by_opponent[p["opponent"]].append(p)
  if p.get("down") is not None: by_down[str(p["down"])].append(p)
 def filtered(d):
  return {k:_metrics(v) for k,v in d.items() if len(v)>=min_sample}
 tendencies={}
 for p in rows:
  k=(_situation(p),_phase_bucket(p), "leading" if (p.get("score_margin") or 0)>0 else "trailing" if (p.get("score_margin") or 0)<0 else "tied_or_unknown")
  tendencies.setdefault(k,[]).append(p)
 return {
  "overall":_metrics(rows),
  "by_situation":filtered(by_situation),
  "by_game_phase":filtered(by_phase),
  "by_score_state":filtered(by_score),
  "by_down":filtered(by_down),
  "by_opponent":filtered(by_opponent),
  "situational_combinations":{"|".join(k):_metrics(v) for k,v in tendencies.items() if len(v)>=min_sample},
  "minimum_sample_threshold":min_sample,
 }

@router.post("/observations")
def ingest_coach_observation(obs: CoachPlayObservation) -> dict[str,Any]:
 if len(_COACH_PLAYS)>=_MAX_RECORDS:
  raise HTTPException(status_code=507,detail="Temporary coach observation capacity reached; connect durable storage and archive records.")
 row=obs.model_dump()
 row["ingested_at"]=datetime.now(timezone.utc).isoformat()
 _COACH_PLAYS.append(row)
 return {"status":"COACH_OBSERVATION_RECORDED","coach_id":obs.coach_id,"coach_name":obs.coach_name,"total_temporary_records":len(_COACH_PLAYS),"record":row}

@router.post("/pattern")
def get_coach_pattern(q: CoachPatternQuery) -> dict[str,Any]:
 rows=_coach_rows(q.coach_id)
 if q.opponent: rows=[x for x in rows if x["opponent"].lower()==q.opponent.lower()]
 if q.phase: rows=[x for x in rows if _phase_bucket(x)==q.phase.lower()]
 if not rows: return {"status":"NO_RECORDED_HISTORY","coach_id":q.coach_id,"message":"No sourced observations found. Do not invent career tendencies."}
 return {"status":"COACH_PATTERN_PROFILE","coach_id":q.coach_id,"coach_name":rows[-1]["coach_name"],"records":len(rows),"date_range":{"first":min(x["event_date"] for x in rows),"last":max(x["event_date"] for x in rows)},"pattern":_pattern(rows,q.min_sample),"limitations":["Only supplied and sourced observations are analyzed.","Career history is not assumed complete.","Tendencies vary by personnel, opponent, era, score and game state.","Small samples are hidden below the minimum threshold."]}

@router.post("/compare")
def compare_coach_patterns(q: CoachMatchupQuery) -> dict[str,Any]:
 a=_coach_rows(q.coach_a_id); b=_coach_rows(q.coach_b_id)
 if not a or not b:
  return {"status":"INSUFFICIENT_COACH_HISTORY","coach_a_records":len(a),"coach_b_records":len(b),"message":"Collect sourced historical observations for both coaches before comparing tendencies."}
 pa=_pattern(a,q.min_sample); pb=_pattern(b,q.min_sample)
 shared=set(pa["by_situation"])&set(pb["by_situation"])
 comparison={}
 for situation in sorted(shared):
  comparison[situation]={
   "coach_a":pa["by_situation"][situation],
   "coach_b":pb["by_situation"][situation],
   "interpretation":"Compare play-call distribution and execution only where each coach meets the sample threshold."
  }
 return {
  "status":"COACH_MATCHUP_PATTERN_COMPARISON",
  "coach_a":{"id":q.coach_a_id,"name":a[-1]["coach_name"],"sample_size":len(a),"profile":pa},
  "coach_b":{"id":q.coach_b_id,"name":b[-1]["coach_name"],"sample_size":len(b),"profile":pb},
  "shared_situations":comparison,"upcoming_context":q.context,
  "matchup_questions":[
   "Which coach has a repeatable tendency in this exact down, distance, phase and score state?",
   "Does the opponent's defensive/offensive style counter that tendency?",
   "Does either coach adapt when the initial plan is stopped?",
   "Are apparent tendencies caused by personnel or score state rather than coach preference?",
   "How much of the apparent edge survives opponent and season adjustment?"
  ],
  "forecast_use":"Pass these features into a separately trained, calibrated outcome model. Do not translate tendency percentages directly into win probability.",
  "persistence":"IN_MEMORY_TEMPORARY"
 }

@router.get("/status")
def coach_pattern_status() -> dict[str,Any]:
 return {"status":"COACH_PATTERN_ENGINE_READY","temporary_observations":len(_COACH_PLAYS),"max_temporary_observations":_MAX_RECORDS,"persistent_storage_connected":False,"required_inputs":["coach identity","opponent","game date/season","score and clock","down and distance","play call/family","result/EPA where available","formation/personnel and defensive look","source and source timestamp"],"next_step":"Connect historical play-by-play and persistent database, then build opponent-adjusted, season-aware coach tendency features for live win-probability models."}


# Cross-league / cross-sport decision records. This broader schema captures
# coaching choices that are not football play calls (timeouts, rotations,
# substitutions, pitching/bullpen choices, line changes, tactics, etc.).
class CoachDecisionObservation(BaseModel):
 coach_id: str
 coach_name: str
 sport: str
 league: str
 team: str
 opponent: str
 event_id: str
 event_date: str
 season: Optional[str] = None
 game_phase: str
 score_state: Optional[str] = None
 clock_or_inning_state: Optional[str] = None
 situation: str
 decision_type: str
 decision: str
 alternative_decisions: list[str] = Field(default_factory=list)
 personnel_context: Optional[dict[str, Any]] = None
 opponent_context: Optional[dict[str, Any]] = None
 outcome: Optional[str] = None
 outcome_value: Optional[float] = None
 success: Optional[bool] = None
 source_name: str
 source_url: str
 source_observed_at: str

_COACH_DECISIONS: list[dict[str,Any]] = []

@router.post("/decisions")
def ingest_general_coach_decision(obs: CoachDecisionObservation) -> dict[str,Any]:
 if len(_COACH_DECISIONS)>=_MAX_RECORDS:
  raise HTTPException(status_code=507,detail="Temporary decision capacity reached; connect durable storage.")
 row=obs.model_dump()
 row["ingested_at"]=datetime.now(timezone.utc).isoformat()
 _COACH_DECISIONS.append(row)
 return {"status":"COACH_DECISION_RECORDED","coach_id":obs.coach_id,"sport":obs.sport,"league":obs.league,"temporary_records":len(_COACH_DECISIONS)}

@router.get("/leagues")
def coach_coverage() -> dict[str,Any]:
 coverage=defaultdict(lambda:{"coaches":set(),"decisions":0,"leagues":set()})
 for row in _COACH_PLAYS:
  k=row.get("sport","unknown")
  coverage[k]["coaches"].add(row["coach_id"])
  coverage[k]["decisions"]+=1
 for row in _COACH_DECISIONS:
  k=row["sport"]
  coverage[k]["coaches"].add(row["coach_id"])
  coverage[k]["decisions"]+=1
  coverage[k]["leagues"].add(row["league"])
 return {
  "status":"OBSERVED_COACH_COVERAGE",
  "coverage":{sport:{"coach_count":len(v["coaches"]),"decision_records":v["decisions"],"leagues":sorted(v["leagues"])} for sport,v in coverage.items()},
  "known_limit":"This reports only records actually ingested. It does not imply all leagues or coaches have been collected.",
  "target_coverage":["NFL","NCAA football","NBA","WNBA","NCAA basketball","NHL","MLB","MLS","top domestic and international soccer leagues","other supported leagues as reliable event-level data becomes available"],
  "collection_requirements":["coach/team identity and tenure by season","event and game-state context","decision/action and viable alternatives","outcome and source provenance","timestamped official or licensed/public data"]
 }

@router.post("/league-matchup")
def compare_cross_league_coaches(q: CoachMatchupQuery) -> dict[str,Any]:
 a=[x for x in _COACH_DECISIONS if x["coach_id"]==q.coach_a_id]
 b=[x for x in _COACH_DECISIONS if x["coach_id"]==q.coach_b_id]
 if not a or not b:
  return {"status":"INSUFFICIENT_DECISION_HISTORY","coach_a_records":len(a),"coach_b_records":len(b),"message":"Need sourced decision histories for both coaches before matchup analysis."}
 sport_leagues=set((x["sport"],x["league"]) for x in a)&set((x["sport"],x["league"]) for x in b)
 def profile(rows):
  by_type=defaultdict(list); by_phase=defaultdict(list); by_situation=defaultdict(list)
  for x in rows:
   by_type[x["decision_type"]].append(x)
   by_phase[x["game_phase"]].append(x)
   by_situation[x["situation"]].append(x)
  def summarize(group):
   out={}
   for key,vals in group.items():
    decided=[v["success"] for v in vals if v.get("success") is not None]
    out[key]={"count":len(vals),"decisions":dict(Counter(v["decision"] for v in vals)),"success_rate":sum(decided)/len(decided) if decided else None,"success_sample_size":len(decided)}
   return out
  return {"decision_types":summarize(by_type),"game_phases":summarize(by_phase),"situations":summarize(by_situation)}
 return {
  "status":"CROSS_SPORT_COACH_DECISION_COMPARISON",
  "coach_a":{"id":q.coach_a_id,"name":a[-1]["coach_name"],"records":len(a),"profile":profile(a)},
  "coach_b":{"id":q.coach_b_id,"name":b[-1]["coach_name"],"records":len(b),"profile":profile(b)},
  "shared_sport_league_pairs":[{"sport":s,"league":l} for s,l in sorted(sport_leagues)],
  "interpretation_rule":"Only compare like-for-like decisions in equivalent situations. If coaches work in different sports or leagues, compare decision-making dimensions descriptively, not raw success rates.",
  "forecast_rule":"Feed matchup-relevant tendencies into the sport-specific calibrated forecast model; do not directly convert a coach's career win percentage or decision frequency into this game's win probability.",
  "persistence":"IN_MEMORY_TEMPORARY"
}
