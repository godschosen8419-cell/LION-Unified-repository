"""Sports analysis curriculum and disciplined forecast contract for LION."""
from datetime import datetime, timezone
from typing import Any
from fastapi import APIRouter

router = APIRouter(prefix="/api/v1/sports/education", tags=["sports-analytics-curriculum"])

CURRICULUM: dict[str, list[str]] = {
 "FOUNDATIONS": ["rules and scoring", "positions and roles", "game states", "event/play-by-play data", "tracking and video-derived data", "source provenance and timestamp quality", "missingness, bias, confounding and data leakage"],
 "STATISTICS": ["mean, median, quantiles, variance and distributions", "per-possession and per-minute rates", "percentiles and z-scores", "confidence intervals and effect sizes", "small-sample uncertainty", "shrinkage and regression to the mean", "Bayesian updating"],
 "TEAM_TACTICS": ["offensive/defensive efficiency", "pace and possession quality", "formations and schemes", "transition and set pieces", "strength of schedule and opponent adjustment", "home/away and venue splits", "coaching, substitutions, rotations and tactical changes"],
 "PLAYER_LINEUPS": ["usage, role, minutes and workload", "on/off and replacement impact", "player-opponent matchup", "lineup combinations and chemistry", "verified injury/availability reports", "rest, travel, fatigue and schedule congestion"],
 "CONTEXT": ["weather, wind, temperature and precipitation", "altitude, roof, court/field dimensions and playing surface", "travel distance and time zones", "officials/rule changes only when reliable and relevant", "late scratches, starters and roster changes"],
 "LIVE_GAME": ["score, clock, period, possession and game state", "play-by-play and tactical changes", "substitution and rotation impact", "distinguish momentum proxies from noise", "sport-specific source freshness limits"],
 "MODELING": ["Elo and strength ratings", "regression and hierarchical models", "Bayesian models and simulations", "chronological validation and walk-forward testing", "leakage prevention", "Brier score, log loss and calibration curves", "MAE/RMSE for continuous outcomes", "subgroup and market-specific validation"],
 "MARKETS": ["odds conversion and implied probability", "vig and fair-price calculation", "line movement and price comparison", "liquidity, limits and market-specific variance", "separate moneyline, spread, total, derivative and player-prop models", "expected value only with calibrated probabilities", "no-bet when evidence or price is inadequate"],
 "REPORTING": ["rank by verified evidence and price-adjusted edge", "show probability, odds, fair price and estimated edge", "show uncertainty, sample size and timestamp", "include supporting and opposing evidence", "state missing data and invalidation triggers", "separate verified facts, model estimates and speculation"],
}

SPORT_METRICS: dict[str, list[str]] = {
 "basketball": ["Pace", "ORtg", "DRtg", "Net Rating", "eFG%", "TS%", "USG%", "AST%", "TOV%", "rebound rates", "shot-zone efficiency", "lineup on/off"],
 "american_football": ["EPA/play", "success rate", "explosive-play rate", "early-down EPA", "pressure rate", "sack rate", "CPOE", "air yards", "red-zone efficiency", "4th-down decision value"],
 "baseball": ["wOBA", "wRC+", "OPS+", "FIP", "xFIP", "xwOBA", "K-BB%", "barrel rate", "exit velocity", "launch angle", "OAA"],
 "hockey": ["xG", "xGF%", "Corsi For%", "Fenwick For%", "high-danger chances", "PP%", "PK%", "GSAx", "zone-entry rate"],
 "soccer": ["xG", "xGA", "xGD", "PPDA", "field tilt", "shot-creating actions", "set-piece xG", "progressive carries and passes"],
}

FORECAST_CONTRACT = {
 "required_fields": ["event_and_market", "forecast_timestamp", "source_timestamps", "model_probability", "market_odds", "fair_price", "estimated_edge", "uncertainty", "sample_size", "supporting_evidence", "counter_evidence", "injury_lineup_status", "weather_venue", "data_quality", "verifier_result", "verdict", "invalidation_triggers"],
 "verdicts": ["STRONG_CANDIDATE", "LEAN", "NO_BET", "BLOCKED_INSUFFICIENT_DATA"],
 "rules": ["Never invent missing facts.", "Schedule metadata is not live observation or video.", "Validate each market type separately.", "High win probability alone is not value; compare the offered price.", "Never suppress contrary evidence or verifier veto.", "Timestamp and preserve forecasts before outcomes are known."]
}

@router.get("/curriculum")
def get_curriculum() -> dict[str, Any]:
 return {"status":"CURRICULUM_DEFINED","issued_at":datetime.now(timezone.utc).isoformat(),"disciplines":CURRICULUM,"sport_metric_glossary":SPORT_METRICS,"forecast_report_contract":FORECAST_CONTRACT,"implementation_note":"This curriculum is available to agents as their analysis checklist. Automated model training and source coverage must be validated separately."}
