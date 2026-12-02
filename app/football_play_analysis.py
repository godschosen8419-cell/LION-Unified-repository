"""Football play-sequence intelligence for forecasting game outcomes.

This module evaluates what teams actually call, when they call it, and how
those calls perform in context. It is transparent descriptive/heuristic
analysis until trained historical play-by-play and calibrated win-probability
models are connected.
"""
from __future__ import annotations
from datetime import datetime, timezone
from typing import Any, Optional
from collections import defaultdict
from fastapi import APIRouter
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/v1/sports/football", tags=["football-play-sequence-intelligence"])

class PlayRecord(BaseModel):
    team: str
    opponent: str
    quarter: int = Field(ge=1, le=5)
    seconds_remaining: int = Field(ge=0, le=900)
    offense_score_before: int
    defense_score_before: int
    down: int = Field(ge=1, le=4)
    distance: float = Field(gt=0, le=99)
    yard_line: float = Field(ge=1, le=99, description="Offense distance from own goal line")
    play_type: str
    yards_gained: float
    first_down: bool = False
    touchdown: bool = False
    turnover: bool = False
    penalty_yards: float = 0
    epa: Optional[float] = None
    success: Optional[bool] = None
    personnel: Optional[str] = None
    formation: Optional[str] = None
    defensive_front: Optional[str] = None
    coverage: Optional[str] = None
    pressure: Optional[bool] = None

class GameSequenceInput(BaseModel):
    event_id: str
    home_team: str
    away_team: str
    plays: list[PlayRecord] = Field(min_length=1)
    source_name: Optional[str] = None
    source_observed_at: Optional[str] = None
    current_quarter: Optional[int] = Field(default=None, ge=1, le=5)
    current_seconds_remaining: Optional[int] = Field(default=None, ge=0, le=900)
    current_home_score: Optional[int] = None
    current_away_score: Optional[int] = None

def _is_success(p: PlayRecord) -> bool:
    if p.success is not None:
        return p.success
    if p.first_down or p.touchdown:
        return True
    # Common football success-rate thresholds; use down/distance, not raw yards.
    threshold = {1: 0.45, 2: 0.60, 3: 1.00, 4: 1.00}[p.down] * p.distance
    return p.yards_gained >= threshold

def _bucket(p: PlayRecord) -> str:
    if p.down == 1: return "1st_down"
    if p.down == 2 and p.distance <= 3: return "2nd_and_short"
    if p.down == 2 and p.distance >= 7: return "2nd_and_long"
    if p.down == 2: return "2nd_and_medium"
    if p.down == 3 and p.distance <= 2: return "3rd_and_short"
    if p.down == 3 and p.distance >= 7: return "3rd_and_long"
    if p.down == 3: return "3rd_and_medium"
    return "4th_down"

def _timing(p: PlayRecord) -> str:
    if p.quarter <= 2: return "early_game"
    if p.quarter == 3: return "third_quarter"
    if p.seconds_remaining <= 120: return "late_game_last_2_minutes"
    if p.seconds_remaining <= 420: return "late_game_last_7_minutes"
    return "fourth_quarter"

def _summarize(records: list[PlayRecord]) -> dict[str, Any]:
    if not records: return {"plays":0}
    successes=sum(_is_success(p) for p in records)
    epa=[p.epa for p in records if p.epa is not None]
    total_yards=sum(p.yards_gained for p in records)
    return {
      "plays":len(records),"successes":successes,"success_rate":round(successes/len(records),4),
      "yards_per_play":round(total_yards/len(records),3),
      "explosive_play_count":sum(p.yards_gained >= (20 if p.play_type.lower() in ("pass","dropback","scramble") else 10) for p in records),
      "negative_play_count":sum(p.yards_gained < 0 for p in records),
      "turnovers":sum(p.turnover for p in records),
      "touchdowns":sum(p.touchdown for p in records),
      "epa_per_play":round(sum(epa)/len(epa),4) if epa else None,
      "epa_coverage":len(epa),
    }

def analyze_sequence(data: GameSequenceInput) -> dict[str, Any]:
    by_team=defaultdict(list); by_team_bucket=defaultdict(list); by_team_timing=defaultdict(list)
    by_team_type=defaultdict(list); situational=defaultdict(list); play_descriptions=[]
    for p in data.plays:
        by_team[p.team].append(p); by_team_bucket[(p.team,_bucket(p))].append(p)
        by_team_timing[(p.team,_timing(p))].append(p)
        by_team_type[(p.team,p.play_type.lower())].append(p)
        situational[(p.team,_bucket(p),p.play_type.lower())].append(p)
    team_reports={}
    for team, plays in by_team.items():
        buckets={b:_summarize(v) for (t,b),v in by_team_bucket.items() if t==team}
        timing={b:_summarize(v) for (t,b),v in by_team_timing.items() if t==team}
        play_types={b:_summarize(v) for (t,b),v in by_team_type.items() if t==team}
        # Identify what the team called most often in each situation and whether it worked.
        tendencies={}
        for (t,b,kind),vals in situational.items():
            if t==team:
                tendencies.setdefault(b,[]).append({"play_type":kind,**_summarize(vals)})
        for b,vals in tendencies.items():
            vals.sort(key=lambda x:x["plays"],reverse=True)
        team_reports[team]={
          "overall":_summarize(plays),"by_down_distance":buckets,
          "by_game_timing":timing,"by_play_type":play_types,
          "play_call_tendencies":tendencies,
        }
    # Determine whether late-game output is meaningfully different from earlier output.
    trend_notes=[]
    for team, report in team_reports.items():
        early=report["by_game_timing"].get("early_game",{})
        late=report["by_game_timing"].get("late_game_last_7_minutes",{})
        if early.get("plays",0)>=4 and late.get("plays",0)>=3:
            delta=late["success_rate"]-early["success_rate"]
            trend_notes.append({"team":team,"finding":"late_game_success_rate_higher" if delta>0 else "late_game_success_rate_lower" if delta<0 else "late_game_success_rate_flat","difference":round(delta,4),"warning":"Small samples and game-state selection can explain the difference."})
    # Infer present scoreboard only from explicitly supplied current state or last play record.
    latest=data.plays[-1]
    home_score=data.current_home_score
    away_score=data.current_away_score
    if home_score is None or away_score is None:
        scores={data.home_team:latest.offense_score_before, data.away_team:latest.defense_score_before}
        home_score=scores.get(data.home_team); away_score=scores.get(data.away_team)
    margin=(home_score-away_score) if home_score is not None and away_score is not None else None
    if margin is None: state="SCORE_UNKNOWN"
    elif margin>0: state="HOME_LEADING"
    elif margin<0: state="AWAY_LEADING"
    else: state="TIED"
    return {
      "event_id":data.event_id,"source_name":data.source_name,"source_observed_at":data.source_observed_at,
      "analysis_timestamp":datetime.now(timezone.utc).isoformat(),
      "sample":{"total_plays":len(data.plays),"teams":list(team_reports),"epa_available":sum(p.epa is not None for p in data.plays)},
      "score_state":{"home_team":data.home_team,"away_team":data.away_team,"home_score":home_score,"away_score":away_score,"margin_home":margin,"state":state},
      "team_analysis":team_reports,"timing_trends":trend_notes,
      "what_this_reveals":[
       "Which play families each team actually uses by down and distance.",
       "Whether those calls are succeeding, producing explosive gains, losing yards or causing turnovers.",
       "How play effectiveness changes across game phases and situational contexts.",
       "Whether a team appears predictable from its observed play-call distribution."
      ],
      "forecasting_cautions":[
       "A team calling a play often does not mean it is effective; compare results and context.",
       "Late-game plays are selected under different score and clock pressure; raw early/late comparisons are confounded.",
       "A few successful plays are not proof of a repeatable edge; report sample size and uncertainty.",
       "EPA must be supplied from a consistent, documented model; raw yards are not a substitute.",
       "Win probability requires calibrated historical play-by-play models and current state, not this descriptive summary alone."
      ],
      "status":"PLAY_SEQUENCE_ANALYZED_DESCRIPTIVE_NOT_CALIBRATED_WIN_PROBABILITY"
    }

@router.post("/plays/analyze")
def analyze_football_plays(payload: GameSequenceInput) -> dict[str,Any]:
    return analyze_sequence(payload)

@router.get("/coaching-study-guide")
def coaching_study_guide() -> dict[str,Any]:
    return {
      "status":"COACHING_KNOWLEDGE_SOURCES_DEFINED",
      "coaches_to_study":[
       {"name":"John Madden","focus":["situational football","fundamentals","player strengths","communication and teaching"]},
       {"name":"Vince Lombardi","focus":["execution","blocking detail","discipline","run-game structure"]},
       {"name":"Bill Walsh","focus":["West Coast offense","timing","spacing","route progressions"]},
       {"name":"Don Shula","focus":["adaptability","preparation","situational management"]},
       {"name":"Tom Landry","focus":["defensive fronts","coverage innovation","formation and personnel strategy"]},
       {"name":"Don Coryell","focus":["vertical passing","route combinations","formation stress"]},
       {"name":"Bill Belichick","focus":["opponent-specific game plans","situational football","matchups and adjustments"]},
       {"name":"Andy Reid","focus":["motion","formation variation","creative personnel","red-zone design"]},
       {"name":"Joe Gibbs","focus":["motion","play action","protection and personnel disguise"]},
       {"name":"Bill Parcells","focus":["field position","risk management","situational discipline"]},
       {"name":"Jimmy Johnson","focus":["roster construction","speed and matchup advantages","defensive fronts"]},
       {"name":"Chuck Noll","focus":["player development","defensive identity","fundamentals"]},
       {"name":"Mike Tomlin","focus":["situational management","defensive adaptability","in-game adjustments"]},
       {"name":"Pete Carroll","focus":["defensive leverage","coverage structure","run-game identity"]}
      ],
      "public_data_sources":[
       {"name":"nflverse","url":"https://github.com/nflverse/nflverse-data","purpose":"Public NFL play-by-play and player/team data, including historical records. Respect dataset documentation and licenses."},
       {"name":"nflfastR","url":"https://github.com/nflverse/nflfastR","purpose":"Play-by-play data processing and expected-points/win-probability model ecosystem."},
       {"name":"Pro Football Hall of Fame","url":"https://www.profootballhof.com/","purpose":"Coach biographies, historical records and documented achievements."},
       {"name":"NFL Football Operations","url":"https://operations.nfl.com/","purpose":"Rules, officiating and game operations context."},
       {"name":"AFCA","url":"https://www.afca.com/","purpose":"Coaching education and public clinic resources."}
      ],
      "study_rule":"Evaluate coaches and strategies using evidence, opponent, era, rules, personnel and game situation. Do not copy a famous coach's play without checking whether it fits the current roster and matchup."
    }
