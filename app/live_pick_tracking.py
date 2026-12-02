"""Live pick probability tracking and forecast learning checkpoints.

Only calibrated model/provider probabilities are displayed as win chances.
Raw score/clock heuristics are not mislabeled as calibrated probabilities.
Records are in-memory until durable database storage is connected.
"""
from __future__ import annotations
from datetime import datetime, timezone
from typing import Any, Optional
from collections import defaultdict
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/v1/sports/live-picks", tags=["live-pick-probability"])
_PICK_HISTORY: dict[str, dict[str, Any]] = {}

class PickStart(BaseModel):
 pick_id: str
 event_id: str
 sport: str
 league: str
 picked_team: str
 opponent: str
 market: str = "winner"
 original_probability: Optional[float] = Field(default=None, gt=0, lt=1)
 original_probability_source: Optional[str] = None
 original_odds_decimal: Optional[float] = Field(default=None, gt=1)
 started_at: Optional[str] = None

class LiveCheckpoint(BaseModel):
 checkpoint_id: str
 phase: str
 period: Optional[str] = None
 clock: Optional[str] = None
 home_team: str
 away_team: str
 home_score: float = Field(ge=0)
 away_score: float = Field(ge=0)
 picked_team_live_probability: Optional[float] = Field(default=None, gt=0, lt=1)
 probability_source: Optional[str] = None
 source_name: str
 source_url: str
 source_observed_at: str
 retrieved_at: Optional[str] = None
 play_sequence_summary: Optional[dict[str, Any]] = None
 coaching_adjustment_notes: list[str] = Field(default_factory=list)
 injury_or_lineup_notes: list[str] = Field(default_factory=list)

class PickUpdate(BaseModel):
 pick_id: str
 checkpoint: LiveCheckpoint

def _stage(phase: str, period: Optional[str]) -> str:
 p=(period or phase).strip().lower()
 if "halftime" in p or p in ("half","ht"): return "HALFTIME"
 if "final" in p or p in ("ft","finished"): return "FINAL"
 if "1" in p or "first" in p: return "Q1"
 if "2" in p or "second" in p: return "Q2"
 if "3" in p or "third" in p: return "Q3"
 if "4" in p or "fourth" in p: return "Q4"
 return phase.upper()

@router.post("/start")
def start_pick(p: PickStart) -> dict[str, Any]:
 if p.pick_id in _PICK_HISTORY:
  raise HTTPException(status_code=409,detail="pick_id already exists; do not overwrite the original forecast")
 if p.original_probability is not None and not p.original_probability_source:
  raise HTTPException(status_code=422,detail="Probability source is required when a probability is supplied")
 record={
  "pick":p.model_dump(),"created_at":datetime.now(timezone.utc).isoformat(),
  "checkpoints":[],"status":"TRACKING","persistence":"IN_MEMORY_TEMPORARY",
  "learning_note":"Original pick is immutable. Each checkpoint is appended for later calibration and outcome review."
 }
 _PICK_HISTORY[p.pick_id]=record
 return {"status":"PICK_TRACKING_STARTED","pick_id":p.pick_id,"record":record}

@router.post("/checkpoint")
def add_checkpoint(u: PickUpdate) -> dict[str,Any]:
 if u.pick_id not in _PICK_HISTORY:
  raise HTTPException(status_code=404,detail="Unknown pick_id; create the original pick first")
 rec=_PICK_HISTORY[u.pick_id]
 cp=u.checkpoint.model_dump()
 cp["stage"]=_stage(cp["phase"],cp.get("period"))
 cp["retrieved_at"]=cp.get("retrieved_at") or datetime.now(timezone.utc).isoformat()
 prior=[x for x in rec["checkpoints"] if x.get("picked_team_live_probability") is not None]
 prev=prior[-1]["picked_team_live_probability"] if prior else rec["pick"].get("original_probability")
 current=cp.get("picked_team_live_probability")
 cp["change_from_previous_probability_points"]=round((current-prev)*100,2) if current is not None and prev is not None else None
 cp["change_from_original_probability_points"]=round((current-rec["pick"]["original_probability"])*100,2) if current is not None and rec["pick"].get("original_probability") is not None else None
 cp["probability_status"]="CALIBRATED_MODEL_OR_PROVIDER_ESTIMATE" if current is not None and cp.get("probability_source") else "NO_CALIBRATED_PERCENTAGE_AVAILABLE"
 if current is not None and not cp.get("probability_source"):
  raise HTTPException(status_code=422,detail="A probability source is required; do not invent a live win percentage")
 rec["checkpoints"].append(cp)
 if cp["stage"]=="FINAL": rec["status"]="FINAL_RECORDED_PENDING_RESULT_ADJUDICATION"
 return {
  "status":"CHECKPOINT_RECORDED","pick_id":u.pick_id,"stage":cp["stage"],
  "picked_team":rec["pick"]["picked_team"],"live_win_probability":current,
  "probability_status":cp["probability_status"],
  "change_from_previous_percentage_points":cp["change_from_previous_probability_points"],
  "change_from_original_percentage_points":cp["change_from_original_probability_points"],
  "score":{"home":cp["home_score"],"away":cp["away_score"]},
  "source":{"name":cp["source_name"],"url":cp["source_url"],"observed_at":cp["source_observed_at"]},
  "coaching_adjustments":cp["coaching_adjustment_notes"],
  "play_sequence_summary":cp["play_sequence_summary"],
  "persistence":"IN_MEMORY_TEMPORARY"
 }

@router.get("/{pick_id}")
def get_pick_timeline(pick_id: str) -> dict[str,Any]:
 if pick_id not in _PICK_HISTORY: raise HTTPException(status_code=404,detail="Unknown pick_id")
 rec=_PICK_HISTORY[pick_id]
 return {"pick":rec["pick"],"status":rec["status"],"checkpoints":rec["checkpoints"],"checkpoint_count":len(rec["checkpoints"]),"persistence":"IN_MEMORY_TEMPORARY"}

@router.get("/learning/calibration")
def get_calibration_summary() -> dict[str,Any]:
 # Calibration requires adjudicated outcomes and stored forecast snapshots.
 return {
  "status":"CALIBRATION_HISTORY_NOT_YET_PERSISTED",
  "metrics":["Brier score","log loss","calibration by probability band","calibration by sport/market/checkpoint","pregame-to-live probability change","closing-line comparison"],
  "required_next_step":"Connect durable Postgres storage and outcome adjudication, then score every archived forecast against final results.",
  "current_memory_pick_count":len(_PICK_HISTORY),
  "warning":"In-memory records disappear on process restart and must not be treated as long-term learning."
 }
