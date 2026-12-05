"""SportsDataIO historical sports-data ingestion for LION agents.

Only schedules, final results, box scores and player/team statistics are
requested. Mixed provider responses are recursively scrubbed of betting
fields before persistence or return. Credentials remain server-side.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
from datetime import date, datetime, timedelta, timezone
from typing import Any

import httpx
from fastapi import APIRouter, Header, HTTPException, Query
from pydantic import BaseModel, Field

from app.signal import get_shared_client, signal_request

router = APIRouter(prefix="/api/v1/sports-data/historical", tags=["sportsdataio-history"])

# Final-only endpoints: no live market or betting endpoints are used.
SPORTS: dict[str, dict[str, str | None]] = {
    "nfl": {
        "games": "https://api.sportsdata.io/v3/nfl/scores/json/ScoresByDateFinal/{date}",
        "boxscore": "https://api.sportsdata.io/v3/nfl/stats/json/BoxScoreFinal/{game_id}",
        "game_id_fields": "ScoreID,GameID",
    },
    "nba": {
        "games": "https://api.sportsdata.io/v3/nba/scores/json/GamesByDateFinal/{date}",
        "boxscore": "https://api.sportsdata.io/v3/nba/stats/json/BoxScoreFinal/{game_id}",
        "game_id_fields": "GameID",
    },
    "mlb": {
        "games": "https://api.sportsdata.io/v3/mlb/scores/json/GamesByDateFinal/{date}",
        "boxscore": "https://api.sportsdata.io/v3/mlb/stats/json/BoxScoreFinal/{game_id}",
        "game_id_fields": "GameID",
    },
    "nhl": {
        "games": "https://api.sportsdata.io/v3/nhl/scores/json/GamesByDateFinal/{date}",
        "boxscore": "https://api.sportsdata.io/v3/nhl/stats/json/BoxScoreFinal/{game_id}",
        "game_id_fields": "GameID",
    },
}

# Deliberately broad: provider score objects can mix statistical data and odds.
FORBIDDEN_KEY_PARTS = (
    "odds", "moneyline", "pointspread", "spreadmoneyline", "overunder",
    "betting", "sportsbook", "wager", "impliedprobability", "linevalue",
    "hometeammoneyline", "awayteammoneyline",
)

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

def _guard(authorization: str | None) -> None:
    if os.getenv("LION_SPORTS_HISTORY_ENABLED", "").lower() != "true":
        raise HTTPException(503, "Historical SportsDataIO ingestion is disabled until storage and access controls are configured.")
    token = os.getenv("LION_SPORTS_HISTORY_TOKEN", "").strip()
    if not token or authorization != "Bearer " + token:
        raise HTTPException(401, "Valid historical-data bearer token required.")

def _scrub(value: Any) -> tuple[Any, int]:
    """Remove betting-related fields recursively; return sanitized data and count."""
    removed = 0
    if isinstance(value, dict):
        clean = {}
        for key, item in value.items():
            normalized = re.sub(r"[^a-z0-9]", "", str(key).lower())
            if any(part in normalized for part in FORBIDDEN_KEY_PARTS):
                removed += 1
                continue
            cleaned, count = _scrub(item)
            removed += count
            clean[key] = cleaned
        return clean, removed
    if isinstance(value, list):
        clean_list = []
        for item in value:
            cleaned, count = _scrub(item)
            removed += count
            clean_list.append(cleaned)
        return clean_list, removed
    return value, 0

def _event_id(row: dict[str, Any], sport: str) -> str | None:
    # NFL BoxScoreFinal is keyed by ScoreID; other feeds use GameID.
    candidates = ("ScoreID", "GameID") if sport == "nfl" else ("GameID", "ScoreID")
    for key in candidates:
        value = row.get(key)
        if value is not None and str(value).strip():
            return str(value)
    return None

class IngestRequest(BaseModel):
    include_boxscores: bool = True
    max_games: int = Field(default=20, ge=1, le=50)

@router.get("/status")
def history_status() -> dict[str, Any]:
    enabled = os.getenv("LION_SPORTS_HISTORY_ENABLED", "").lower() == "true"
    key_set = bool(os.getenv("SPORTS_DATA_API_KEY", "").strip())
    with _db() as con:
        event_count = con.execute("SELECT COUNT(*) FROM historical_events").fetchone()[0]
        box_count = con.execute("SELECT COUNT(*) FROM historical_boxscores").fetchone()[0]
    return {
        "enabled": enabled, "sportsdataio_key_configured": key_set,
        "storage_path_configured": bool(os.getenv("LION_SPORTS_HISTORY_DB")),
        "stored_events": event_count, "stored_boxscores": box_count,
        "supported_sports": sorted(SPORTS),
        "odds_access": "PROHIBITED",
        "data_mode": "historical_final_results_and_statistics_only",
    }

@router.post("/ingest/{sport}/{event_date}")
async def ingest_date(
    sport: str, event_date: str, body: IngestRequest,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    _guard(authorization)
    sport = sport.lower()
    if sport not in SPORTS:
        raise HTTPException(422, "Supported sports are nfl, nba, mlb and nhl.")
    try:
        parsed_date = date.fromisoformat(event_date)
    except ValueError:
        raise HTTPException(422, "Date must use YYYY-MM-DD.")
    if parsed_date.isoformat() != event_date:
        raise HTTPException(422, "Date must use YYYY-MM-DD.")
    key = os.getenv("SPORTS_DATA_API_KEY", "").strip()
    if not key:
        raise HTTPException(503, "SPORTS_DATA_API_KEY is not configured in BERGAN.")
    spec = SPORTS[sport]
    games_url = str(spec["games"]).format(date=event_date)
    client = get_shared_client()
    headers = {"Ocp-Apim-Subscription-Key": key}
    try:
        response = await signal_request(client, "GET", games_url, headers=headers)
        if response.status_code in (401, 403):
            raise HTTPException(502, "SportsDataIO rejected the key or historical-feed entitlement.")
        if response.status_code == 429:
            raise HTTPException(429, "SportsDataIO rate limit reached; retry later.")
        response.raise_for_status()
        payload = response.json()
    except HTTPException:
        raise
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(502, "SportsDataIO historical games request failed: " + type(exc).__name__)
    if not isinstance(payload, list):
        raise HTTPException(502, "Unexpected SportsDataIO response shape; expected a list of games.")
    sanitized_games, removed_games = _scrub(payload)
    retrieved_at = _now()
    stored = 0
    skipped = 0
    boxscores_saved = 0
    boxscore_errors: list[dict[str, str]] = []
    selected = sanitized_games[:body.max_games]
    with _db() as con:
        for original, clean in zip(payload[:body.max_games], selected):
            event_id = _event_id(original, sport)
            if not event_id:
                skipped += 1
                continue
            con.execute(
                "INSERT INTO historical_events VALUES (?,?,?,?,?,?) "
                "ON CONFLICT(sport,event_id) DO UPDATE SET event_date=excluded.event_date, "
                "retrieved_at=excluded.retrieved_at, payload_json=excluded.payload_json",
                (sport, event_id, event_date, "SportsDataIO", retrieved_at, json.dumps(clean)),
            )
            stored += 1
            box_url = spec["boxscore"]
            if body.include_boxscores and box_url:
                try:
                    detail = await signal_request(
                        client, "GET", str(box_url).format(game_id=event_id), headers=headers
                    )
                    if detail.status_code in (401, 403):
                        boxscore_errors.append({"event_id": event_id, "status": "NOT_ENTITLED_OR_UNAUTHORIZED"})
                        continue
                    if detail.status_code == 429:
                        boxscore_errors.append({"event_id": event_id, "status": "RATE_LIMITED"})
                        continue
                    detail.raise_for_status()
                    clean_detail, _ = _scrub(detail.json())
                    con.execute(
                        "INSERT INTO historical_boxscores VALUES (?,?,?,?) "
                        "ON CONFLICT(sport,event_id) DO UPDATE SET retrieved_at=excluded.retrieved_at, payload_json=excluded.payload_json",
                        (sport, event_id, _now(), json.dumps(clean_detail)),
                    )
                    boxscores_saved += 1
                except (httpx.HTTPError, ValueError):
                    boxscore_errors.append({"event_id": event_id, "status": "FETCH_OR_PARSE_ERROR"})
    return {
        "status": "INGESTED" if stored else "NO_EVENTS_STORED",
        "provider": "SportsDataIO", "sport": sport, "date": event_date,
        "events_returned": len(payload), "events_stored": stored, "events_skipped": skipped,
        "boxscores_stored": boxscores_saved, "boxscore_errors": boxscore_errors,
        "betting_fields_removed": removed_games,
        "odds_policy": "No betting fields are persisted or returned.",
        "retrieved_at": retrieved_at,
        "historical_caveat": "SportsDataIO historical records are latest corrected records, not point-in-time pregame snapshots. Use only prior-game data for blind pregame features.",
    }

@router.get("/dataset/{sport}")
def get_dataset(sport: str, authorization: str | None = Header(default=None)) -> dict[str, Any]:
    _guard(authorization)
    sport = sport.lower()
    if sport not in SPORTS:
        raise HTTPException(422, "Supported sports are nfl, nba, mlb and nhl.")
    with _db() as con:
        events = con.execute(
            "SELECT event_id,event_date,retrieved_at,payload_json FROM historical_events WHERE sport=? ORDER BY event_date,event_id",
            (sport,),
        ).fetchall()
        boxscores = con.execute(
            "SELECT event_id,retrieved_at,payload_json FROM historical_boxscores WHERE sport=?",
            (sport,),
        ).fetchall()
    return {
        "provider": "SportsDataIO", "sport": sport,
        "event_count": len(events), "boxscore_count": len(boxscores),
        "events": [
            {"event_id": row["event_id"], "event_date": row["event_date"],
             "retrieved_at": row["retrieved_at"], "data": json.loads(row["payload_json"])}
            for row in events
        ],
        "boxscores": [
            {"event_id": row["event_id"], "retrieved_at": row["retrieved_at"],
             "data": json.loads(row["payload_json"])}
            for row in boxscores
        ],
        "odds_policy": "Betting fields are excluded.",
    }

 
@router.post("/ingest-range/{sport}")
async def ingest_date_range(
    sport: str,
    start_date: date = Query(...),
    end_date: date = Query(...),
    include_boxscores: bool = True,
    max_days: int = Query(default=14, ge=1, le=31),
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    """Ingest a bounded historical date window sequentially to respect provider quotas."""
    _guard(authorization)
    if sport.lower() not in SPORTS:
        raise HTTPException(422, "Supported sports are nfl, nba, mlb and nhl.")
    if end_date < start_date:
        raise HTTPException(422, "end_date must be on or after start_date.")
    day_count = (end_date - start_date).days + 1
    if day_count > max_days:
        raise HTTPException(422, f"Range contains {day_count} days; maximum per request is {max_days}. Split the historical import into smaller windows.")
    results = []
    current = start_date
    while current <= end_date:
        result = await ingest_date(
            sport.lower(), current.isoformat(),
            IngestRequest(include_boxscores=include_boxscores, max_games=50),
            authorization,
        )
        results.append(result)
        current += timedelta(days=1)
    return {
        "provider": "SportsDataIO", "sport": sport.lower(),
        "start_date": start_date.isoformat(), "end_date": end_date.isoformat(),
        "days_processed": len(results),
        "events_stored": sum(item["events_stored"] for item in results),
        "boxscores_stored": sum(item["boxscores_stored"] for item in results),
        "betting_fields_removed": sum(item["betting_fields_removed"] for item in results),
        "daily_results": results,
        "status": "RANGE_INGESTED",
        "odds_policy": "Odds fields are recursively removed and never stored.",
    }

 
@router.get("/training-feed/{sport}")
def training_feed(
    sport: str,
    limit: int = Query(default=500, ge=1, le=5000),
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    """Read odds-scrubbed historical records for authorized LION training workers."""
    _guard(authorization)
    sport = sport.lower()
    if sport not in SPORTS:
        raise HTTPException(422, "Supported sports are nfl, nba, mlb and nhl.")
    with _db() as con:
        rows = con.execute(
            "SELECT e.event_id,e.event_date,e.retrieved_at,e.payload_json,b.payload_json AS boxscore_json "
            "FROM historical_events e LEFT JOIN historical_boxscores b "
            "ON e.sport=b.sport AND e.event_id=b.event_id "
            "WHERE e.sport=? ORDER BY e.event_date DESC,e.event_id LIMIT ?",
            (sport, limit),
        ).fetchall()
    records = []
    for row in rows:
        event_data = json.loads(row["payload_json"])
        boxscore_data = json.loads(row["boxscore_json"]) if row["boxscore_json"] else None
        clean_event, event_removed = _scrub(event_data)
        clean_box, box_removed = _scrub(boxscore_data)
        records.append({
            "event_id": row["event_id"], "event_date": row["event_date"],
            "retrieved_at": row["retrieved_at"], "game_record": clean_event,
            "boxscore": clean_box, "betting_fields_removed_on_read": event_removed + box_removed,
            "pregame_blindness_warning": "Final game and boxscore outcomes are labels only; do not expose them to agents before their historical prediction is locked."
        })
    return {
        "provider": "SportsDataIO", "sport": sport, "record_count": len(records),
        "records": records, "feed_role": "AUTHORIZED_HISTORICAL_TRAINING_INPUT",
        "odds_policy": "No bookmaker odds, betting markets or price fields are included.",
        "temporal_integrity": "Use only features available before each game's prediction cutoff; keep final scores and boxscores in the adjudication/label stage until picks are locked."
    }
