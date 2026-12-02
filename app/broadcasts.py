"""Multi-sport schedule and broadcast discovery for BERGAN.

ESPN's publicly accessible scoreboard endpoint is used for schedule/event
metadata where available. Broadcast labels and watch links are emitted only
when supplied by the upstream event payload. This is not a video proxy and
does not unlock subscription streams. Additional licensed provider adapters
can be added without changing the response contract.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

import httpx
from fastapi import APIRouter, Query

router = APIRouter(prefix="/api/v1/broadcasts", tags=["broadcast-discovery"])

# ESPN site API sport/league paths. Extendable; unsupported leagues return a
# provider error rather than fabricated schedule entries.
SPORTS: dict[str, list[str]] = {
    "football": ["nfl", "college-football"],
    "basketball": ["nba", "wnba", "mens-college-basketball", "womens-college-basketball"],
    "hockey": ["nhl", "mens-college-hockey"],
    "baseball": ["mlb", "college-baseball"],
    "soccer": ["eng.1", "usa.1", "mex.1", "uefa.champions", "fifa.world"],
    "tennis": ["atp", "wta"],
    "golf": ["pga", "lpga"],
    "racing": ["f1", "irl", "nascar-premier"],
    "mma": ["ufc"],
    "rugby": ["rugby"],
    "cricket": ["icc"],
    "lacrosse": ["mlax", "wlax"],
    "volleyball": ["mens-college-volleyball", "womens-college-volleyball"],
}
LEAGUE_TO_SPORT = {league: sport for sport, leagues in SPORTS.items() for league in leagues}
ESPN_BASE = "https://site.api.espn.com/apis/site/v2/sports"


def _utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def _access_class(broadcast: dict[str, Any]) -> str:
    """Conservative classification; unknown is never mislabeled free."""
    names = " ".join(str(broadcast.get(k, "")) for k in ("market", "media", "type", "name")).lower()
    if any(word in names for word in ("free", "over-the-air", "ota", "local antenna")):
        return "FREE_OTA"
    if any(word in names for word in ("espn+", "peacock", "paramount+", "prime video",
                                      "amazon", "netflix", "max", "apple tv", "subscription")):
        return "PAID_STREAM"
    if any(word in names for word in ("cbs", "fox", "nbc", "abc", "the cw", "ion")):
        return "BROADCAST_NETWORK_ACCESS_VARIES"
    if names:
        return "ACCESS_UNCONFIRMED"
    return "ACCESS_UNCONFIRMED"


def _event_record(event: dict[str, Any], league: str, sport: str) -> dict[str, Any]:
    competitions = event.get("competitions") or []
    competition = competitions[0] if competitions else {}
    competitors = competition.get("competitors") or []
    teams: dict[str, str] = {}
    for item in competitors:
        side = item.get("homeAway")
        team = item.get("team") or {}
        if side:
            teams[side] = team.get("displayName") or team.get("name") or "Unknown"
    broadcasts = competition.get("broadcasts") or []
    if not broadcasts:
        broadcasts = competition.get("geoBroadcasts") or []
    outlets: list[dict[str, Any]] = []
    for item in broadcasts:
        names = item.get("names") or []
        outlet_name = ", ".join(str(n) for n in names) if names else (
            item.get("media", {}).get("shortName") or item.get("name") or "Broadcast listing"
        )
        urls = item.get("market", {}).get("url") or item.get("url")
        watch_url = urls if isinstance(urls, str) else None
        if watch_url and urlparse(watch_url).scheme not in {"https", "http"}:
            watch_url = None
        outlets.append({
            "name": outlet_name,
            "access": _access_class(item),
            "watch_url": watch_url,
            "region": item.get("market", {}).get("type") or item.get("market", {}).get("displayName"),
            "source_note": "Upstream broadcast metadata; verify local market and subscription terms.",
        })
    status = (event.get("status") or {}).get("type") or {}
    links = event.get("links") or []
    event_url = next((x.get("href") for x in links if x.get("rel") and "summary" in x["rel"]), None)
    return {
        "event_id": str(event.get("id") or ""),
        "sport": sport,
        "league": league,
        "name": event.get("name") or event.get("shortName"),
        "start_time": event.get("date"),
        "home_team": teams.get("home"),
        "away_team": teams.get("away"),
        "status": status.get("name", "UNKNOWN"),
        "status_detail": status.get("detail"),
        "broadcasts": outlets,
        "event_url": event_url,
        "video_stream_confirmed": False,
        "video_note": "A schedule/broadcast listing is not proof that playable video is available.",
        "source": "ESPN public scoreboard metadata",
    }


async def _fetch_league(client: httpx.AsyncClient, sport: str, league: str,
                        date: str | None, limit: int) -> dict[str, Any]:
    url = f"{ESPN_BASE}/{sport}/{league}/scoreboard"
    params: dict[str, Any] = {"limit": limit}
    if date:
        params["dates"] = date
    try:
        response = await client.get(url, params=params)
        if response.status_code == 404:
            return {"league": league, "status": "UNSUPPORTED_BY_PROVIDER", "events": []}
        response.raise_for_status()
        payload = response.json()
        events = [_event_record(e, league, sport) for e in payload.get("events", [])]
        return {"league": league, "status": "CONNECTED", "events": events}
    except (httpx.HTTPError, ValueError):
        return {"league": league, "status": "UPSTREAM_UNAVAILABLE", "events": []}


@router.get("/catalog")
def broadcast_catalog() -> dict[str, Any]:
    return {
        "sports": [{"sport": sport, "leagues": leagues} for sport, leagues in SPORTS.items()],
        "access_labels": ["FREE_OTA", "FREE_STREAM", "PAID_TV", "PAID_STREAM",
                          "BROADCAST_NETWORK_ACCESS_VARIES", "RESTRICTED", "ACCESS_UNCONFIRMED"],
        "provider": "ESPN public scoreboard metadata",
        "coverage_note": "Catalog lists supported discovery targets, not a guarantee that every league has current provider data.",
    }


@router.get("/events")
async def discover_events(
    sport: str | None = Query(default=None, description="Sport category, e.g. basketball"),
    league: str | None = Query(default=None, description="League key, e.g. nba"),
    date: str | None = Query(default=None, description="Optional YYYYMMDD date"),
    limit: int = Query(default=100, ge=1, le=300),
) -> dict[str, Any]:
    if not sport and not league:
        targets = [(s, l) for s, leagues in SPORTS.items() for l in leagues]
    elif league:
        mapped = LEAGUE_TO_SPORT.get(league.lower())
        if not mapped:
            return {"status": "UNSUPPORTED_LEAGUE", "events": [], "retrieved_at": _utc()}
        targets = [(mapped, league.lower())]
    else:
        key = sport.lower() if sport else ""
        if key not in SPORTS:
            return {"status": "UNSUPPORTED_SPORT", "events": [], "retrieved_at": _utc()}
        targets = [(key, l) for l in SPORTS[key]]

    timeout = httpx.Timeout(12.0, connect=5.0)
    async with httpx.AsyncClient(timeout=timeout, headers={"User-Agent": "LION-BERGAN/1.0"}) as client:
        results = await asyncio.gather(*[
            _fetch_league(client, s, l, date, limit) for s, l in targets
        ])
    events = [event for result in results for event in result["events"]]
    events.sort(key=lambda e: e.get("start_time") or "")
    connected = sum(1 for result in results if result["status"] == "CONNECTED")
    return {
        "status": "CONNECTED" if connected else "NO_PROVIDER_DATA",
        "provider": "ESPN public scoreboard metadata",
        "retrieved_at": _utc(),
        "date_filter": date,
        "league_results": results,
        "events": events,
        "count": len(events),
        "live_video_streams_confirmed": 0,
        "access_policy": "No paywall bypass; watch links are supplied only when upstream metadata provides them.",
    }


@router.get("/health")
def broadcast_health() -> dict[str, Any]:
    return {
        "status": "READY",
        "schedule_provider": "ESPN public scoreboard metadata",
        "licensed_video_provider_connected": False,
        "additional_provider_credentials_required": ["WATCHMODE_API_KEY (optional discovery enrichment)"],
        "video_proxy": False,
    }
