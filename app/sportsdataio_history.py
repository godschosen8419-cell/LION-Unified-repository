"""SportsDataIO historical statistics connector for LION.

Uses only Basic final-score feeds and dedicated PlayerGame/TeamGame statistics
feeds. It does not call betting, odds, mixed game-info, or bookmaker endpoints.
Credentials are read only from BERGAN environment variables.
"""
from __future__ import annotations

import json
import os
import sqlite3
from datetime import date, datetime, timedelta, timezone
from typing import Any

import httpx
from fastapi import APIRouter, Header, HTTPException, Query
from pydantic import BaseModel, Field

from app.signal import get_shared_client, signal_request

router = APIRouter(prefix="/api/v1/sports-data/historical", tags=["sportsdataio-history"])

# Each endpoint below returns only ScoreBasic, PlayerGame, or TeamGame records.
# NFL history is week-based; the other three sports support date-based feeds.
SPORTS: dict[str, dict[str, str | None]] = {
    "nfl": {
        "games_week": "https://api.sportsdata.io/v3/nfl/scores/json/ScoresBasicFinal/{season}/{week}",
        "players_week": "https://api.sportsdata.io/v3/nfl/stats/json/PlayerGameStatsByWeekFinal/{season}/{week}",
        "teams_week": "https://api.sportsdata.io/v3/nfl/stats/json/TeamGameStatsFinal/{season}/{week}",
    },
    "nba": {
        "games_date": "https://api.sportsdata.io/v3/nba/scores/json/ScoresBasicFinal/{date}",
        "players_date": "https://api.sportsdata.io/v3/nba/stats/json/PlayerGameStatsByDateFinal/{date}",
        "teams_date": "https://api.sportsdata.io/v3/nba/stats/json/TeamGameStatsByDateFinal/{date}",
    },
    "mlb": {
        "games_date": "https://api.sportsdata.io/v3/mlb/scores/json/ScoresBasicFinal/{date}",
        "players_date": "https://api.sportsdata.io/v3/mlb/stats/json/PlayerGameStatsByDateFinal/{date}",
        "teams_date": "https://api.sportsdata.io/v3/mlb/scores/json/TeamGameStatsByDateFinal/{date}",
    },
    "nhl": {
        "games_date": "https://api.sportsdata.io/v3/nhl/scores/json/ScoresBasicFinal/{date}",
        "players_date": "https://api.sportsdata.io/v3/nhl/stats/json/PlayerGameStatsByDateFinal/{date}",
        "teams_date": "https://api.sportsdata.io/v3/nhl/stats/json/TeamGameStatsByDateFinal/{date}",
    },
}

def _now() -> str:
    return datetime.now(timezone.utc).isoformat()

def _db() -> sqlite3.Connection:
    path = os.getenv("LION_SPORTS_HISTORY_DB", "./data/lion_sports_history.sqlite3")
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    con.executescript("""
    CREATE TABLE IF NOT EXISTS historical_events (
      sport TEXT NOT NULL, event_id TEXT NOT NULL, event_date TEXT NOT NULL,
      provider TEXT NOT NULL, retrieved_at TEXT NOT NULL, payload_json TEXT NOT NULL,
      PRIMARY KEY (sport, event_id)
    );
    CREATE TABLE IF NOT EXISTS historical_boxscores (
      sport TEXT NOT NULL, event_id TEXT NOT NULL, retrieved_at TEXT NOT NULL,
      payload_json TEXT NOT NULL, PRIMARY KEY (sport, event_id),
      FOREIGN KEY (sport, event_id) REFERENCES historical_events(sport, event_id)
    );
    """)
    return con

def _guard(authorization: str | None) -> str:
    if os.getenv("LION_SPORTS_HISTORY_ENABLED", "").lower() != "true":
        raise HTTPException(503, "Historical SportsDataIO ingestion is disabled until storage and access controls are configured.")
    token = os.getenv("LION_SPORTS_HISTORY_TOKEN", "").strip()
    if not token or authorization != "Bearer " + token:
        raise HTTPException(401, "Valid historical-data bearer token required.")
    key = os.getenv("SPORTS_DATA_API_KEY", "").strip()
    if not key:
        raise HTTPException(503, "SPORTS_DATA_API_KEY is not configured in BERGAN.")
    return key

async def _get_list(client: httpx.AsyncClient, url: str, key: str) -> list[dict[str, Any]]:
    response = await signal_request(
        client, "GET", url, headers={"Ocp-Apim-Subscription-Key": key}
    )
    if response.status_code in (401, 403):
        raise HTTPException(502, "SportsDataIO rejected the key or the requested historical-feed entitlement.")
    if response.status_code == 429:
        raise HTTPException(429, "SportsDataIO rate limit reached; retry the historical import later.")
    try:
        response.raise_for_status()
        payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(502, "SportsDataIO statistics request failed: " + type(exc).__name__)
    if not isinstance(payload, list):
        raise HTTPException(502, "Unexpected SportsDataIO response; expected a list of statistical records.")
    return payload

def _event_id(row: dict[str, Any]) -> str | None:
    for key in ("ScoreID", "GameID", "GlobalGameID", "GameKey"):
        value = row.get(key)
        if value is not None and str(value).strip():
            return str(value)
    return None

def _store(
    sport: str, event_date: str, games: list[dict[str, Any]],
    players: list[dict[str, Any]], teams: list[dict[str, Any]],
) -> dict[str, int]:
    retrieved_at = _now()
    stored = skipped = 0
    player_by_event: dict[str, list[dict[str, Any]]] = {}
    team_by_event: dict[str, list[dict[str, Any]]] = {}
    for row in players:
        event_id = _event_id(row)
        if event_id:
            player_by_event.setdefault(event_id, []).append(row)
    for row in teams:
        event_id = _event_id(row)
        if event_id:
            team_by_event.setdefault(event_id, []).append(row)
    with _db() as con:
        for game in games:
            event_id = _event_id(game)
            if not event_id:
                skipped += 1
                continue
            con.execute(
                "INSERT INTO historical_events VALUES (?,?,?,?,?,?) "
                "ON CONFLICT(sport,event_id) DO UPDATE SET event_date=excluded.event_date, "
                "retrieved_at=excluded.retrieved_at, payload_json=excluded.payload_json",
                (sport, event_id, event_date, "SportsDataIO", retrieved_at, json.dumps(game)),
            )
            stat_bundle = {
                "player_game_stats": player_by_event.get(event_id, []),
                "team_game_stats": team_by_event.get(event_id, []),
            }
            con.execute(
                "INSERT INTO historical_boxscores VALUES (?,?,?,?) "
                "ON CONFLICT(sport,event_id) DO UPDATE SET retrieved_at=excluded.retrieved_at, payload_json=excluded.payload_json",
                (sport, event_id, retrieved_at, json.dumps(stat_bundle)),
            )
            stored += 1
    return {"events_stored": stored, "events_skipped": skipped}

class IngestRequest(BaseModel):
    include_player_and_team_stats: bool = True
    max_games: int = Field(default=50, ge=1, le=100)

@router.get("/status")
def history_status() -> dict[str, Any]:
    enabled = os.getenv("LION_SPORTS_HISTORY_ENABLED", "").lower() == "true"
    key_set = bool(os.getenv("SPORTS_DATA_API_KEY", "").strip())
    with _db() as con:
        event_count = con.execute("SELECT COUNT(*) FROM historical_events").fetchone()[0]
        stats_count = con.execute("SELECT COUNT(*) FROM historical_boxscores").fetchone()[0]
    return {
        "enabled": enabled, "sportsdataio_key_configured": key_set,
        "storage_path_configured": bool(os.getenv("LION_SPORTS_HISTORY_DB")),
        "stored_events": event_count, "stored_stat_bundles": stats_count,
        "supported_sports": sorted(SPORTS),
        "sportsdataio_endpoints": "BASIC_FINAL_SCORES_AND_PLAYER_TEAM_STATS_ONLY",
        "odds_endpoints_called": False,
        "mode": "historical_final_results_and_statistics_only",
    }

@router.post("/ingest/{sport}/{event_date}")
async def ingest_date(
    sport: str, event_date: str, body: IngestRequest,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    key = _guard(authorization)
    sport = sport.lower()
    if sport not in SPORTS:
        raise HTTPException(422, "Supported sports are nfl, nba, mlb and nhl.")
    if sport == "nfl":
        raise HTTPException(422, "NFL historical imports are week-based. Use /ingest-week/nfl/{season}/{week}.")
    try:
        parsed_date = date.fromisoformat(event_date)
    except ValueError:
        raise HTTPException(422, "Date must use YYYY-MM-DD.")
    if parsed_date.isoformat() != event_date:
        raise HTTPException(422, "Date must use YYYY-MM-DD.")
    spec = SPORTS[sport]
    client = get_shared_client()
    games = await _get_list(client, str(spec["games_date"]).format(date=event_date), key)
    players: list[dict[str, Any]] = []
    teams: list[dict[str, Any]] = []
    if body.include_player_and_team_stats and games:
        players, teams = await _fetch_date_stats(client, spec, event_date, key)
    games = games[:body.max_games]
    saved = _store(sport, event_date, games, players, teams)
    return {
        "status": "INGESTED" if saved["events_stored"] else "NO_EVENTS_STORED",
        "provider": "SportsDataIO", "sport": sport, "date": event_date,
        "events_returned": len(games), **saved,
        "player_stat_rows_returned": len(players), "team_stat_rows_returned": len(teams),
        "odds_endpoints_called": False,
        "data_sources": ["ScoreBasic final results", "PlayerGame final statistics", "TeamGame final statistics"],
        "historical_caveat": "Final scores and same-game stats are labels/adjudication data. Historical pregame features must be restricted to information available before each prediction cutoff.",
    }

async def _fetch_date_stats(client: httpx.AsyncClient, spec: dict[str, str | None], event_date: str, key: str):
    players = await _get_list(client, str(spec["players_date"]).format(date=event_date), key)
    teams = await _get_list(client, str(spec["teams_date"]).format(date=event_date), key)
    return players, teams

@router.post("/ingest-week/nfl/{season}/{week}")
async def ingest_nfl_week(
    season: str, week: int, body: IngestRequest,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    key = _guard(authorization)
    if not season.isdigit() and not (season[:-3].isdigit() and season[-3:] in {"PRE", "REG", "POST"}):
        raise HTTPException(422, "NFL season must look like 2025, 2025REG, 2025PRE or 2025POST.")
    if week < 0 or week > 22:
        raise HTTPException(422, "NFL week must be within the provider's season-week range.")
    spec = SPORTS["nfl"]
    client = get_shared_client()
    suffix = {"season": season, "week": week}
    games = await _get_list(client, str(spec["games_week"]).format(**suffix), key)
    players: list[dict[str, Any]] = []
    teams: list[dict[str, Any]] = []
    if body.include_player_and_team_stats and games:
        players = await _get_list(client, str(spec["players_week"]).format(**suffix), key)
        teams = await _get_list(client, str(spec["teams_week"]).format(**suffix), key)
    games = games[:body.max_games]
    event_date = season
    saved = _store("nfl", event_date, games, players, teams)
    return {
        "status": "INGESTED" if saved["events_stored"] else "NO_EVENTS_STORED",
        "provider": "SportsDataIO", "sport": "nfl", "season": season, "week": week,
        "events_returned": len(games), **saved,
        "player_stat_rows_returned": len(players), "team_stat_rows_returned": len(teams),
        "odds_endpoints_called": False,
        "data_sources": ["ScoreBasic final results", "PlayerGame final statistics", "TeamGame final statistics"],
    }

@router.post("/ingest-range/{sport}")
async def ingest_date_range(
    sport: str,
    start_date: date = Query(...),
    end_date: date = Query(...),
    include_player_and_team_stats: bool = True,
    max_days: int = Query(default=14, ge=1, le=31),
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    _guard(authorization)
    sport = sport.lower()
    if sport not in {"nba", "mlb", "nhl"}:
        raise HTTPException(422, "Date-range imports support nba, mlb and nhl. NFL imports use season/week.")
    if end_date < start_date:
        raise HTTPException(422, "end_date must be on or after start_date.")
    day_count = (end_date - start_date).days + 1
    if day_count > max_days:
        raise HTTPException(422, f"Range contains {day_count} days; maximum per request is {max_days}. Split the historical import into smaller windows.")
    results = []
    current = start_date
    while current <= end_date:
        result = await ingest_date(
            sport, current.isoformat(),
            IngestRequest(include_player_and_team_stats=include_player_and_team_stats, max_games=100),
            authorization,
        )
        results.append(result)
        current += timedelta(days=1)
    return {
        "provider": "SportsDataIO", "sport": sport,
        "start_date": start_date.isoformat(), "end_date": end_date.isoformat(),
        "days_processed": len(results),
        "events_stored": sum(item["events_stored"] for item in results),
        "status": "RANGE_INGESTED",
        "daily_results": results,
        "odds_endpoints_called": False,
    }

@router.get("/training-feed/{sport}")
def training_feed(
    sport: str,
    limit: int = Query(default=500, ge=1, le=5000),
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    """Read final score labels and stats for authorized LION training workers."""
    _guard(authorization)
    sport = sport.lower()
    if sport not in SPORTS:
        raise HTTPException(422, "Supported sports are nfl, nba, mlb and nhl.")
    with _db() as con:
        rows = con.execute(
            "SELECT e.event_id,e.event_date,e.retrieved_at,e.payload_json,b.payload_json AS stats_json "
            "FROM historical_events e LEFT JOIN historical_boxscores b "
            "ON e.sport=b.sport AND e.event_id=b.event_id "
            "WHERE e.sport=? ORDER BY e.event_date DESC,e.event_id LIMIT ?",
            (sport, limit),
        ).fetchall()
    return {
        "provider": "SportsDataIO", "sport": sport, "record_count": len(rows),
        "records": [
            {"event_id": row["event_id"], "event_date": row["event_date"],
             "retrieved_at": row["retrieved_at"], "final_score_label": json.loads(row["payload_json"]),
             "player_and_team_stats": json.loads(row["stats_json"]) if row["stats_json"] else None}
            for row in rows
        ],
        "feed_role": "AUTHORIZED_HISTORICAL_TRAINING_INPUT",
        "odds_endpoints_called": False,
        "temporal_integrity": "Use chronological splits. Do not expose a game's final score or same-game stats to agents until that game's pick is locked. Use only earlier games for pregame features."
    }
