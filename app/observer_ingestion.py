"""Live observer source discovery and ESPN scoreboard ingestion.

ESPN's public scoreboard is the first no-key live adapter. Other commercial
providers are listed as candidates but are not represented as connected until
a credentialed adapter returns real data.
"""
from __future__ import annotations

import hashlib
import os
from datetime import datetime, timezone
from typing import Any

import httpx
from fastapi import APIRouter, HTTPException, Query
from app.signal import get_shared_client, signal_request

router = APIRouter(prefix="/api/v1/observer", tags=["reliable-observer"])
ESPN = "https://site.api.espn.com/apis/site/v2/sports"
LEAGUES = {
    "nfl": ("football", "nfl"),
    "college-football": ("football", "college-football"),
    "nba": ("basketball", "nba"),
    "wnba": ("basketball", "wnba"),
    "mens-college-basketball": ("basketball", "mens-college-basketball"),
    "womens-college-basketball": ("basketball", "womens-college-basketball"),
    "nhl": ("hockey", "nhl"),
    "mlb": ("baseball", "mlb"),
    "eng.1": ("soccer", "eng.1"),
    "usa.1": ("soccer", "usa.1"),
    "uefa.champions": ("soccer", "uefa.champions"),
}


def _utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def _obj(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _event(event: dict[str, Any], league: str, sport: str, fetched_at: str) -> dict[str, Any]:
    competitions = event.get("competitions") if isinstance(event.get("competitions"), list) else []
    comp = _obj(competitions[0]) if competitions else {}
    competitors = comp.get("competitors") if isinstance(comp.get("competitors"), list) else []
    teams: dict[str, dict[str, Any]] = {}
    for item in competitors:
        item = _obj(item)
        side = item.get("homeAway")
        team = _obj(item.get("team"))
        if side in ("home", "away"):
            teams[side] = {"id": team.get("id"), "name": team.get("displayName") or team.get("name")}
    status = _obj(_obj(event.get("status")).get("type"))
    comp_status = _obj(comp.get("status"))
    scores: dict[str, float | None] = {}
    for item in competitors:
        item = _obj(item)
        side, raw = item.get("homeAway"), item.get("score")
        if side in ("home", "away"):
            try:
                scores[side] = float(raw) if raw is not None else None
            except (ValueError, TypeError):
                scores[side] = None
    return {
        "event_id": str(event.get("id") or ""),
        "sport": sport,
        "league": league,
        "event_name": event.get("name") or event.get("shortName"),
        "scheduled_at": event.get("date"),
        "home_team": teams.get("home"),
        "away_team": teams.get("away"),
        "home_score": scores.get("home"),
        "away_score": scores.get("away"),
        "game_state": status.get("state", "unknown"),
        "status_detail": status.get("detail"),
        "period": comp_status.get("period"),
        "clock": comp_status.get("displayClock"),
        "source": "ESPN public scoreboard",
        "source_url": f"{ESPN}/{sport}/{league}/scoreboard",
        "source_observed_at": fetched_at,
        "retrieved_at": fetched_at,
        "payload_sha256": None,
    }


@router.get("/sources")
def source_catalog() -> dict[str, Any]:
    candidates = [
        {"id": "espn_public", "status": "ADAPTER_IMPLEMENTED", "auth": "none",
         "coverage": "Scoreboards and event state for listed leagues", "url": "https://site.api.espn.com/apis/site/v2/sports"},
        {"id": "the_odds_api", "status": "CREDENTIAL_CONFIGURED" if os.getenv("ODDS_API_KEY") else "AWAITING_SERVER_KEY",
         "auth": "ODDS_API_KEY", "coverage": "Events, bookmaker odds and selected scores", "url": "https://the-odds-api.com/liveapi/guides/v4/"},
        {"id": "rolling_insights_datafeeds", "status": "AWAITING_ACCOUNT_TOKEN",
         "auth": "RSC_token", "coverage": "NFL/NBA/MLB/NHL/NCAA schedules, live stats, players, depth charts, injuries and play-by-play",
         "url": "https://docs.datafeeds.rolling-insights.com/"},
        {"id": "sportsapi_app", "status": "ADAPTER_IMPLEMENTED" if os.getenv("SPORTSAPI_API_KEY") else "AWAITING_BEARER_KEY",
         "auth": "SPORTSAPI_API_KEY (Bearer)", "coverage": "Authenticated multi-sport sport catalog and livescores endpoints",
         "url": "https://sportsapi.app/docs"},
        {"id": "sportdb_io", "status": "AWAITING_API_KEY",
         "auth": "X-API-Key", "coverage": "Football, basketball, tennis, hockey fixtures, scores, odds, lineups and stats",
         "url": "https://sportdb.io/docs"},
    ]
    return {"retrieved_at": _utc(), "sources": candidates,
            "rule": "A listed candidate is not a live connection. Only ADAPTER_IMPLEMENTED plus a successful request is counted as connected."}


@router.get("/discover")
async def discover_live(
    league: str = Query(default="nfl", description="ESPN league key, e.g. nfl, nba, nhl, mlb, college-football"),
    date: str | None = Query(default=None, description="Optional YYYYMMDD date"),
) -> dict[str, Any]:
    if league not in LEAGUES:
        raise HTTPException(status_code=422, detail={"supported_leagues": sorted(LEAGUES)})
    sport, league_key = LEAGUES[league]
    url = f"{ESPN}/{sport}/{league_key}/scoreboard"
    params = {"dates": date} if date else {}
    client = get_shared_client()
    try:
        response = await signal_request(client, "GET", url, params=params)
        response.raise_for_status()
        payload = response.json()
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="ESPN scoreboard request timed out")
    except (httpx.HTTPError, ValueError):
        raise HTTPException(status_code=502, detail="ESPN scoreboard source unavailable or invalid JSON")
    fetched_at = _utc()
    digest = hashlib.sha256(response.content).hexdigest()
    raw_events = payload.get("events") if isinstance(payload, dict) else []
    events = [_event(_obj(item), league_key, sport, fetched_at) for item in (raw_events or [])]
    for item in events:
        item["payload_sha256"] = digest
    return {
        "status": "CONNECTED" if response.status_code == 200 else "HTTP_ERROR",
        "provider": "ESPN_PUBLIC_SCOREBOARD",
        "http_status": response.status_code,
        "source_url": url,
        "retrieved_at": fetched_at,
        "payload_sha256": digest,
        "event_count": len(events),
        "events": events,
        "verification": {
            "https": url.startswith("https://"),
            "provider_identity": "PUBLIC_ENDPOINT_IDENTITY_ONLY",
            "independent_corroboration": "NOT_PERFORMED",
            "freshness": "retrieval timestamp recorded; event source timestamp is scheduled_at and is not a live observation timestamp",
            "trusted_release": False,
        },
    }
