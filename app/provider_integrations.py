"""Server-side sports provider integrations for LION/BERGAN.

Provider credentials are read only from Render environment variables. This
module deliberately exposes a small allow-list of SportsDataIO endpoints and
does not provide a generic upstream URL proxy.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any

import httpx
from fastapi import APIRouter, Query

from app.signal import get_shared_client, signal_request

router = APIRouter(prefix="/api/v1", tags=["sports-integrations"])
SPORTSDATA_BASE = "https://api.sportsdata.io/v3/nfl/scores/json"
ODDS_BASE = "https://api.the-odds-api.com/v4"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _season(value: str) -> str:
    # SportsDataIO season identifiers are values such as 2026REG or 2026POST.
    if len(value) not in (4, 7) or not value[:4].isdigit():
        raise ValueError("season must look like 2026, 2026REG, or 2026POST")
    if len(value) == 7 and value[4:] not in ("REG", "POST", "PRE"):
        raise ValueError("season suffix must be REG, POST, or PRE")
    return value


async def _provider_json(
    provider: str, url: str, *, params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None, historical: bool = False,
) -> dict[str, Any]:
    client = get_shared_client()
    try:
        response = await signal_request(
            client, "GET", url, params=params or {}, headers=headers or {}
        )
        if response.status_code in (401, 403):
            return {"status": "AUTH_FAILED", "provider": provider, "data": None,
                    "is_live": not historical, "retrieved_at": _now(),
                    "upstream_http_status": response.status_code}
        if response.status_code == 404:
            return {"status": "NOT_FOUND", "provider": provider, "data": None,
                    "is_live": not historical, "retrieved_at": _now(),
                    "upstream_http_status": 404}
        if response.status_code == 429:
            return {"status": "RATE_LIMITED", "provider": provider, "data": None,
                    "is_live": not historical, "retrieved_at": _now(),
                    "upstream_http_status": 429}
        response.raise_for_status()
        return {"status": "CONNECTED", "provider": provider, "data": response.json(),
                "is_live": not historical, "retrieved_at": _now(),
                "upstream_http_status": response.status_code,
                "historical": historical}
    except httpx.TimeoutException:
        return {"status": "TIMEOUT", "provider": provider, "data": None,
                "is_live": not historical, "retrieved_at": _now()}
    except (httpx.HTTPError, ValueError):
        return {"status": "UPSTREAM_ERROR", "provider": provider, "data": None,
                "is_live": not historical, "retrieved_at": _now()}


@router.get("/sportsdataio/nfl/scores")
async def sportsdataio_scores(
    season: str = Query(..., min_length=4, max_length=7),
    week: int = Query(..., ge=1, le=25),
) -> dict[str, Any]:
    """Weekly NFL scoreboard; supports regular/postseason season identifiers."""
    key = os.getenv("SPORTS_DATA_API_KEY", "").strip()
    if not key:
        return {"status": "MISSING_CREDENTIALS", "provider": "sportsdataio",
                "data": None, "is_live": False, "retrieved_at": _now()}
    try:
        season_id = _season(season)
    except ValueError as exc:
        return {"status": "INVALID_REQUEST", "provider": "sportsdataio",
                "message": str(exc), "data": None, "is_live": False}
    return await _provider_json(
        "sportsdataio",
        f"{SPORTSDATA_BASE}/ScoresByWeek/{season_id}/{week}",
        headers={"Ocp-Apim-Subscription-Key": key},
        historical=season_id[:4] < str(datetime.now(timezone.utc).year),
    )


@router.get("/sportsdataio/nfl/player-season-stats")
async def sportsdataio_player_stats(
    season: str = Query(..., min_length=4, max_length=7),
    player_id: int = Query(..., ge=1),
) -> dict[str, Any]:
    """Historical/current season statistics for one NFL player."""
    key = os.getenv("SPORTS_DATA_API_KEY", "").strip()
    if not key:
        return {"status": "MISSING_CREDENTIALS", "provider": "sportsdataio",
                "data": None, "is_live": False, "retrieved_at": _now()}
    try:
        season_id = _season(season)
    except ValueError as exc:
        return {"status": "INVALID_REQUEST", "provider": "sportsdataio",
                "message": str(exc), "data": None, "is_live": False}
    return await _provider_json(
        "sportsdataio",
        f"{SPORTSDATA_BASE}/PlayerSeasonStatsByPlayer/{season_id}/{player_id}",
        headers={"Ocp-Apim-Subscription-Key": key},
        historical=season_id[:4] < str(datetime.now(timezone.utc).year),
    )


@router.get("/sportsdataio/nfl/team-season-stats")
async def sportsdataio_team_stats(
    season: str = Query(..., min_length=4, max_length=7),
) -> dict[str, Any]:
    """Season team statistics for model features and historical comparisons."""
    key = os.getenv("SPORTS_DATA_API_KEY", "").strip()
    if not key:
        return {"status": "MISSING_CREDENTIALS", "provider": "sportsdataio",
                "data": None, "is_live": False, "retrieved_at": _now()}
    try:
        season_id = _season(season)
    except ValueError as exc:
        return {"status": "INVALID_REQUEST", "provider": "sportsdataio",
                "message": str(exc), "data": None, "is_live": False}
    return await _provider_json(
        "sportsdataio", f"{SPORTSDATA_BASE}/TeamSeasonStats/{season_id}",
        headers={"Ocp-Apim-Subscription-Key": key},
        historical=season_id[:4] < str(datetime.now(timezone.utc).year),
    )


@router.get("/sportsdataio/nfl/injuries")
async def sportsdataio_injuries(
    season: str = Query(..., min_length=4, max_length=7),
) -> dict[str, Any]:
    """NFL injury report feed, subject to the account's SportsDataIO entitlement."""
    key = os.getenv("SPORTS_DATA_API_KEY", "").strip()
    if not key:
        return {"status": "MISSING_CREDENTIALS", "provider": "sportsdataio",
                "data": None, "is_live": False, "retrieved_at": _now()}
    try:
        season_id = _season(season)
    except ValueError as exc:
        return {"status": "INVALID_REQUEST", "provider": "sportsdataio",
                "message": str(exc), "data": None, "is_live": False}
    return await _provider_json(
        "sportsdataio", f"{SPORTSDATA_BASE}/Injuries/{season_id}",
        headers={"Ocp-Apim-Subscription-Key": key},
        historical=season_id[:4] < str(datetime.now(timezone.utc).year),
    )


@router.get("/odds/historical")
async def historical_odds(
    sport: str = Query("americanfootball_nfl", min_length=3, max_length=80),
    date: str = Query(..., min_length=20, max_length=40,
                      description="ISO-8601 snapshot timestamp, e.g. 2026-11-01T17:00:00Z"),
    regions: str = Query("us", min_length=2, max_length=40),
    markets: str = Query("h2h,spreads,totals", min_length=2, max_length=100),
) -> dict[str, Any]:
    """Historical odds snapshots; The Odds API historical access is plan-gated."""
    key = os.getenv("ODDS_API_KEY", "").strip()
    if not key:
        return {"status": "MISSING_CREDENTIALS", "provider": "the_odds_api",
                "data": None, "is_live": False, "historical": True,
                "retrieved_at": _now()}
    return await _provider_json(
        "the_odds_api",
        f"{ODDS_BASE}/historical/sports/{sport}/odds",
        params={"apiKey": key, "date": date, "regions": regions,
                "markets": markets, "oddsFormat": "american"},
        historical=True,
    )


@router.get("/video-learning/sources")
def video_learning_sources() -> dict[str, Any]:
    """Catalog official/public video discovery entry points; no stream scraping."""
    return {
        "status": "CATALOG_ONLY",
        "sources": [
            {"name": "NFL Video", "url": "https://www.nfl.com/videos/",
             "content": "Official NFL highlights and clips", "access": "availability varies"},
            {"name": "NFL+", "url": "https://www.nfl.com/plus/",
             "content": "NFL subscription video product", "access": "subscription required"},
            {"name": "ESPN Video", "url": "https://www.espn.com/video/",
             "content": "Sports highlights and analysis", "access": "availability varies"},
            {"name": "Official NFL YouTube", "url": "https://www.youtube.com/@NFL",
             "content": "Official NFL video channel", "access": "public videos subject to platform terms"},
            {"name": "TheSportsDB", "url": "https://www.thesportsdb.com/",
             "content": "Sports event and media metadata", "access": "API tier and coverage vary"},
        ],
        "video_ingestion_enabled": False,
        "analysis_note": (
            "This endpoint lists legitimate discovery sources only. It does not download, "
            "proxy, or bypass access controls on subscription video. Automated video "
            "analysis requires a separately authorized video input and a configured "
            "multimodal analysis service."
        ),
        "retrieved_at": _now(),
    }
