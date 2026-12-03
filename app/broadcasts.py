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
from app.config import get_settings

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


def _mapping(value: Any) -> dict[str, Any]:
    """Return nested provider data only when it is an object."""
    return value if isinstance(value, dict) else {}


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
    # ESPN payloads vary by league and can contain malformed/null/string
    # entries. Normalize every nested collection before dereferencing it.
    event = _mapping(event)
    raw_competitions = event.get("competitions")
    competitions = [x for x in raw_competitions if isinstance(x, dict)] if isinstance(raw_competitions, list) else []
    competition = competitions[0] if competitions else {}
    raw_competitors = competition.get("competitors")
    competitors = [x for x in raw_competitors if isinstance(x, dict)] if isinstance(raw_competitors, list) else []
    teams: dict[str, str] = {}
    for item in competitors:
        side = item.get("homeAway")
        team = _mapping(item.get("team"))
        if side:
            teams[side] = team.get("displayName") or team.get("name") or "Unknown"
    raw_broadcasts = competition.get("broadcasts")
    broadcasts = [x for x in raw_broadcasts if isinstance(x, dict)] if isinstance(raw_broadcasts, list) else []
    if not broadcasts:
        raw_geo = competition.get("geoBroadcasts")
        broadcasts = [x for x in raw_geo if isinstance(x, dict)] if isinstance(raw_geo, list) else []
    outlets: list[dict[str, Any]] = []
    for item in broadcasts:
        names = item.get("names") or []
        if not isinstance(names, list):
            names = []
        media = _mapping(item.get("media"))
        market = _mapping(item.get("market"))
        outlet_name = ", ".join(str(n) for n in names) if names else (
            media.get("shortName") or item.get("name") or "Broadcast listing"
        )
        urls = market.get("url") or item.get("url")
        watch_url = urls if isinstance(urls, str) else None
        if watch_url and urlparse(watch_url).scheme not in {"https", "http"}:
            watch_url = None
        outlets.append({
            "name": outlet_name,
            "access": _access_class(item),
            "watch_url": watch_url,
            "region": market.get("type") or market.get("displayName") or (item.get("market") if isinstance(item.get("market"), str) else None),
            "source_note": "Upstream broadcast metadata; verify local market and subscription terms.",
        })
    status = _mapping(_mapping(event.get("status")).get("type"))
    competition_status = _mapping(competition.get("status"))
    scores: dict[str, float] = {}
    for item in competitors:
        side = item.get("homeAway")
        raw_score = item.get("score")
        if side and raw_score is not None:
            try:
                scores[side] = float(raw_score)
            except (TypeError, ValueError):
                pass
    raw_links = event.get("links")
    links = [x for x in raw_links if isinstance(x, dict)] if isinstance(raw_links, list) else []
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
        "status_state": status.get("state", "unknown"),
        "status_detail": status.get("detail"),
        "home_score": scores.get("home"),
        "away_score": scores.get("away"),
        "period": competition_status.get("period"),
        "clock": competition_status.get("displayClock"),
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
        "broadcasters_to_monitor": ["ESPN", "ESPN2", "ESPN+", "ABC", "CBS", "FOX", "FS1", "FS2", "NBC", "TNT", "TBS", "truTV", "USA Network", "The CW", "ION", "NFL Network", "NBA TV", "NHL Network", "MLB Network", "SEC Network", "ACC Network", "Big Ten Network", "Peacock", "Paramount+", "Prime Video", "Netflix", "Apple TV+", "Max", "YouTube"],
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


_LAST_INGEST: dict[str, Any] = {
    "status": "NEVER_RUN",
    "retrieved_at": None,
    "events_seen": 0,
    "reports_written": 0,
    "live_events": 0,
    "provider_errors": [],
}


@router.post("/ingest/run")
async def run_ingestion(
    sport: str | None = Query(default=None, description="Optional sport category"),
    league: str | None = Query(default=None, description="Optional league key"),
    max_events: int = Query(default=120, ge=1, le=250),
) -> dict[str, Any]:
    """Pull public scoreboards, enrich active games, and send each event through all three agents."""
    global _LAST_INGEST
    from app.sports_agents import SportsObservation, ingest_observation

    if not sport and not league:
        targets = [(s, l) for s, leagues in SPORTS.items() for l in leagues]
    elif league:
        mapped = LEAGUE_TO_SPORT.get(league.lower())
        if not mapped:
            return {"status": "UNSUPPORTED_LEAGUE", "events_seen": 0, "reports": []}
        targets = [(mapped, league.lower())]
    else:
        key = sport.lower() if sport else ""
        if key not in SPORTS:
            return {"status": "UNSUPPORTED_SPORT", "events_seen": 0, "reports": []}
        targets = [(key, l) for l in SPORTS[key]]

    retrieved = datetime.now(timezone.utc)
    timeout = httpx.Timeout(12.0, connect=5.0)
    async with httpx.AsyncClient(timeout=timeout, headers={"User-Agent": "LION-BERGAN/1.0"}) as client:
        league_results = await asyncio.gather(*[
            _fetch_league(client, s, l, None, 100) for s, l in targets
        ])
        normalized = [e for result in league_results for e in result["events"]]
        normalized = normalized[:max_events]

        async def fetch_summary(event: dict[str, Any]) -> dict[str, Any]:
            if event.get("status_state") != "in":
                return {}
            url = f"{ESPN_BASE}/{event['sport']}/{event['league']}/summary"
            try:
                response = await client.get(url, params={"event": event["event_id"]})
                response.raise_for_status()
                return response.json()
            except (httpx.HTTPError, ValueError):
                return {}

        active = [e for e in normalized if e.get("status_state") == "in"][:30]
        summaries = await asyncio.gather(*[fetch_summary(e) for e in active])
        summary_by_id = {e["event_id"]: data for e, data in zip(active, summaries)}

    async with httpx.AsyncClient(timeout=httpx.Timeout(15.0, connect=6.0), headers={"User-Agent": "Mozilla/5.0 LION-BERGAN/1.0"}) as second_client:
        second_feed = await fetch_thesportsdb_day(second_client)
        network_feeds = await fetch_network_schedule_sources(second_client)
    second_events = second_feed.get("events", [])
    second_index: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for item in second_events:
        pair = (_norm_team(item.get("home_team")), _norm_team(item.get("away_team")))
        if all(pair):
            second_index.setdefault(pair, []).append(item)

    reports: list[dict[str, Any]] = []
    errors = [r["league"] for r in league_results if r["status"] != "CONNECTED"]
    for event in normalized:
        if not event.get("event_id") or not event.get("home_team") or not event.get("away_team"):
            continue
        state = event.get("status_state")
        status_map = {"pre": "scheduled", "in": "in_progress", "post": "final"}
        game_status = status_map.get(state, "unknown")
        detail = str(event.get("status_detail") or "")
        if "half" in detail.lower():
            game_status = "halftime"
        summary = summary_by_id.get(event["event_id"], {})
        play_description = None
        plays = summary.get("plays") or {}
        play_items = plays.get("items", []) if isinstance(plays, dict) else plays
        if isinstance(play_items, list) and play_items:
            last_play = play_items[-1]
            play_description = last_play.get("text") or last_play.get("shortText")
        scoring = summary.get("scoringPlays") or []
        if isinstance(scoring, list) and scoring:
            play_description = scoring[-1].get("text") or play_description
        report = ingest_observation(SportsObservation(
            event_id=event["event_id"],
            sport=event["sport"],
            league=event["league"],
            home_team=event["home_team"],
            away_team=event["away_team"],
            source_name="ESPN public scoreboard",
            source_url=f"{ESPN_BASE}/{event['sport']}/{event['league']}/scoreboard",
            source_type="public_scoreboard",
            observed_at=retrieved.isoformat(),
            game_status=game_status,
            game_clock=event.get("clock"),
            period=str(event.get("period")) if event.get("period") is not None else None,
            home_score=event.get("home_score"),
            away_score=event.get("away_score"),
            play_description=play_description,
            raw_reference=event.get("event_url"),
        ))
        report["source"]["summary_feed_connected"] = bool(summary)
        report["source"]["feed_timestamp_type"] = "BERGAN_FETCH_TIME"
        report["source"]["provider_event_status"] = event.get("status")
        report["source"]["broadcasts"] = event.get("broadcasts", [])
        pair = (_norm_team(event.get("home_team")), _norm_team(event.get("away_team")))
        second_matches = second_index.get(pair, [])
        report["source"]["independent_cross_check"] = {
            "provider": "TheSportsDB",
            "status": "MATCHED" if second_matches else "NO_MATCH",
            "matches": second_matches[:2],
            "note": "Independent schedule metadata only; not independent live-score confirmation.",
        }
        report["source"]["network_broadcast_cross_checks"] = match_network_listings(
            event.get("home_team"), event.get("away_team"), network_feeds
        )
        report["analyst"]["calculations"]["feed_enrichment"] = {
            "summary_feed_connected": bool(summary),
            "play_description_available": bool(play_description),
            "independent_schedule_match": bool(second_matches),
        }
        reports.append(report)

    live_count = sum(1 for report in reports if report["is_live"])
    _LAST_INGEST = {
        "status": "CONNECTED" if any(r["status"] == "CONNECTED" for r in league_results) else "NO_PROVIDER_DATA",
        "retrieved_at": retrieved.isoformat(),
        "events_seen": len(normalized),
        "reports_written": len(reports),
        "live_events": live_count,
        "provider_errors": errors,
        "leagues_connected": [r["league"] for r in league_results if r["status"] == "CONNECTED"],
        "secondary_provider": second_feed["status"],
        "secondary_events_seen": len(second_events),
        "network_sources_connected": [name for name, data in network_feeds.items() if data.get("status") == "CONNECTED"],
        "network_listing_matches": sum(
            1 for report in reports
            for item in report["source"].get("network_broadcast_cross_checks", {}).values()
            if item.get("status") == "MATCHED"
        ),
    }
    return {**_LAST_INGEST, "reports": reports[:50], "reports_returned": min(len(reports), 50),
            "agent_pipeline": ["LIVE_OBSERVER", "MATHEMATICAL_ANALYST", "INDEPENDENT_VERIFIER"],
            "note": "Scores and play details are only populated when the upstream public feed supplies them. Video is not ingested by this endpoint."}


@router.get("/ingest/status")
def ingestion_status() -> dict[str, Any]:
    return {
        **_LAST_INGEST,
        "source": "ESPN public scoreboard + TheSportsDB independent daily schedule",
        "schedule": "BEST_EFFORT_EVERY_5_MINUTES_WHILE_SERVICE_AWAKE",
        "automatic_recurring_schedule": True,
        "secondary_provider": "TheSportsDB",
    }


THESPORTSDB_BASE = "https://www.thesportsdb.com/api/v1/json/123"

def _norm_team(value: str | None) -> str:
    import re
    return re.sub(r"[^a-z0-9]", "", (value or "").lower())

async def fetch_thesportsdb_day(client: httpx.AsyncClient, sport_name: str | None = None) -> dict[str, Any]:
    """Independent schedule metadata source; free tier is not a live-score feed."""
    day = datetime.now(timezone.utc).date().isoformat()
    params: dict[str, str] = {"d": day}
    if sport_name:
        params["s"] = sport_name
    try:
        response = await client.get(f"{THESPORTSDB_BASE}/eventsday.php", params=params)
        response.raise_for_status()
        payload = response.json()
        events = payload.get("events") or []
        normalized = []
        for item in events:
            normalized.append({
                "provider": "TheSportsDB",
                "provider_event_id": item.get("idEvent"),
                "sport": item.get("strSport"),
                "league": item.get("strLeague"),
                "home_team": item.get("strHomeTeam"),
                "away_team": item.get("strAwayTeam"),
                "event_name": item.get("strEvent"),
                "date": item.get("dateEvent"),
                "time": item.get("strTime"),
                "venue": item.get("strVenue"),
                "status": "SCHEDULE_METADATA_ONLY",
                "source_url": f"{THESPORTSDB_BASE}/eventsday.php",
            })
        return {"status": "CONNECTED", "provider": "TheSportsDB", "events": normalized}
    except (httpx.HTTPError, ValueError):
        return {"status": "UPSTREAM_UNAVAILABLE", "provider": "TheSportsDB", "events": []}

async def periodic_ingestion_loop() -> None:
    """Best-effort five-minute polling while this web process is awake."""
    while True:
        try:
            await run_ingestion(max_events=200)
        except Exception:
            pass
        await asyncio.sleep(300)


from html.parser import HTMLParser

NETWORK_SOURCES: dict[str, dict[str, str]] = {
    "NBC": {"kind": "official_schedule", "url": "https://www.nbcsports.com/watch/schedule"},
    "ABC": {"kind": "official_schedule_via_espn", "url": "https://www.espn.com/watch/schedule/_/type/upcoming"},
    "TNT": {"kind": "public_schedule_listing", "url": "https://www.tvinsider.com/network/tnt/schedule/"},
    "TBS": {"kind": "public_schedule_listing", "url": "https://www.tvinsider.com/network/tbs/schedule/"},
}
DISCOVERY_AGGREGATORS = {
    "SportsMediaWatch": "https://www.sportsmediawatch.com/tv-schedules/",
}


class _VisibleText(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style", "noscript", "svg"}:
            self.skip += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript", "svg"} and self.skip:
            self.skip -= 1

    def handle_data(self, data: str) -> None:
        if not self.skip:
            value = " ".join(data.split())
            if value:
                self.parts.append(value)


async def fetch_network_schedule_sources(client: httpx.AsyncClient) -> dict[str, Any]:
    """Check public network schedule pages and return grounded discovery text/links."""
    checks: dict[str, Any] = {}
    urls = {**{k: v["url"] for k, v in NETWORK_SOURCES.items()},
            **DISCOVERY_AGGREGATORS}
    async def check(name: str, url: str) -> tuple[str, dict[str, Any]]:
        try:
            response = await client.get(url, follow_redirects=True)
            response.raise_for_status()
            parser = _VisibleText()
            parser.feed(response.text)
            visible = parser.parts
            joined = " | ".join(visible)
            return name, {
                "status": "CONNECTED",
                "http_status": response.status_code,
                "source_url": str(response.url),
                "title_or_schedule_text": visible[:250],
                "searchable_text": joined[:120000],
                "listing_snippets": _listing_snippets(visible),
                "content_type": response.headers.get("content-type"),
                "data_type": "PUBLIC_LISTING_PAGE_NOT_LIVE_VIDEO",
            }
        except (httpx.HTTPError, ValueError):
            return name, {"status": "UNAVAILABLE", "source_url": url}
    results = await asyncio.gather(*[check(name, url) for name, url in urls.items()])
    checks.update(dict(results))
    return checks


@router.get("/network-sources")
async def network_sources() -> dict[str, Any]:
    timeout = httpx.Timeout(15.0, connect=6.0)
    async with httpx.AsyncClient(timeout=timeout, headers={"User-Agent": "Mozilla/5.0 LION-BERGAN/1.0"}) as client:
        checks = await fetch_network_schedule_sources(client)
    return {
        "retrieved_at": _utc(),
        "broadcasters": NETWORK_SOURCES,
        "discovery_aggregators": DISCOVERY_AGGREGATORS,
        "checks": checks,
        "note": "Public schedules and listings only. A page response does not establish playable video access or a live data feed.",
    }


def _listing_snippets(parts: list[str]) -> list[str]:
    """Extract likely sports schedule rows from visible page text, not hidden player data."""
    import re
    sports_terms = ("nba", "wnba", "nfl", "nhl", "mlb", "ncaa", "college", "soccer",
                    "premier league", "golf", "tennis", "racing", "nascar", "formula 1",
                    "ufc", "boxing", "hockey", "basketball", "football", "baseball")
    output: list[str] = []
    for part in parts:
        clean = " ".join(part.split())
        if len(clean) > 260:
            continue
        if any(term in clean.lower() for term in sports_terms) and (
            re.search(r"\b\d{1,2}:\d{2}\s*(?:AM|PM)?\b", clean, re.I)
            or re.search(r"\b(?:live|today|tonight|vs\.?| at )\b", clean, re.I)
        ):
            output.append(clean)
    return output[:200]


def match_network_listings(home: str | None, away: str | None,
                           feeds: dict[str, Any]) -> dict[str, Any]:
    """Match both teams in the same visible listing text; never infer a match from a page hit."""
    home_key, away_key = _norm_team(home), _norm_team(away)
    result: dict[str, Any] = {}
    for network, feed in feeds.items():
        text_blob = _norm_team(feed.get("searchable_text"))
        matched = bool(home_key and away_key and home_key in text_blob and away_key in text_blob)
        snippets = []
        if matched:
            for snippet in feed.get("listing_snippets", []):
                normalized = _norm_team(snippet)
                if home_key in normalized and away_key in normalized:
                    snippets.append(snippet)
        result[network] = {
            "status": "MATCHED" if snippets else ("PAGE_CONNECTED_NO_EVENT_MATCH" if feed.get("status") == "CONNECTED" else "SOURCE_UNAVAILABLE"),
            "source_url": feed.get("source_url"),
            "matched_listings": snippets[:5],
            "note": "Visible public schedule text match only; not confirmation of video playback or live-score data.",
        }
    return result


@router.get("/video-availability")
async def video_availability(
    date: str | None = Query(default=None, description="Optional US local date YYYY-MM-DD"),
    limit: int = Query(default=100, ge=1, le=250),
) -> dict[str, Any]:
    """Discover licensed event viewing options; never proxies or unlocks playback."""
    from datetime import date as date_type, timedelta

    settings = get_settings()
    if not settings.watchmode_api_key:
        return {
            "status": "MISSING_CREDENTIALS",
            "required_environment_variable": "WATCHMODE_API_KEY",
            "events": [],
            "video_playback": "NOT_PROVIDED_BY_DISCOVERY_API",
            "next_step": "Add a Watchmode API key to the Render backend environment, then retry.",
        }

    params: dict[str, Any] = {"region": "US", "limit": limit, "include_sources": "true"}
    if date:
        try:
            day = date_type.fromisoformat(date)
        except ValueError:
            return {"status": "INVALID_DATE", "expected": "YYYY-MM-DD", "events": []}
        params["date_from"] = day.isoformat()
        params["date_to"] = (day + timedelta(days=1)).isoformat()

    def normalize_links(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        output: list[dict[str, Any]] = []
        for item in items:
            for link in item.get("links") or []:
                url = link.get("url")
                if url and urlparse(url).scheme not in {"https", "http"}:
                    url = None
                requires = link.get("requires_subscription")
                link_type = (link.get("type") or "").lower()
                if requires is False and link_type in {"player", "event"}:
                    access = "FREE_LISTED_PLAYER_LINK_NOT_PLAYBACK_VERIFIED"
                elif requires is False:
                    access = "NO_SUBSCRIPTION_LISTED_INFORMATION_OR_SERVICE_LINK"
                elif requires is True:
                    access = "SUBSCRIPTION_REQUIRED"
                else:
                    access = "ACCESS_UNCONFIRMED"
                output.append({
                    "provider": item.get("name") or item.get("provider_name"),
                    "platform": link.get("platform"),
                    "type": link.get("type"),
                    "url": url,
                    "affiliate": link.get("affiliate"),
                    "requires_subscription": requires,
                    "access": access,
                    "refresh_after": link.get("refresh_after"),
                })
        return output

    timeout = httpx.Timeout(15.0, connect=6.0)
    try:
        async with httpx.AsyncClient(timeout=timeout, headers={
            "X-API-Key": settings.watchmode_api_key,
            "Accept": "application/json",
            "User-Agent": "LION-BERGAN/1.0",
        }) as client:
            response = await client.get("https://api.watchmode.com/v1/live-events/", params=params)
        if response.status_code in (401, 403):
            return {"status": "INVALID_OR_UNAUTHORIZED_CREDENTIAL_OR_PLAN", "events": [], "http_status": response.status_code}
        if response.status_code == 429:
            return {"status": "RATE_LIMITED", "events": [], "http_status": 429}
        response.raise_for_status()
        payload = response.json()
        raw_events = payload.get("events", []) if isinstance(payload, dict) else payload
        events: list[dict[str, Any]] = []
        for event in raw_events[:limit]:
            sources = event.get("sources") or []
            destinations = event.get("event_destinations") or []
            events.append({
                "event_id": event.get("id"),
                "name": event.get("name"),
                "event_type": event.get("event_type"),
                "start_time": event.get("start_time"),
                "status": event.get("status"),
                "league": (event.get("league") or {}).get("name") if isinstance(event.get("league"), dict) else event.get("league"),
                "home_team": (event.get("home_team") or {}).get("name") if isinstance(event.get("home_team"), dict) else event.get("home_team"),
                "away_team": (event.get("away_team") or {}).get("name") if isinstance(event.get("away_team"), dict) else event.get("away_team"),
                "channels": event.get("channels") or [],
                "viewing_options": normalize_links(sources),
                "event_destinations": normalize_links(destinations),
                "sources_state": event.get("sources_state", "unknown"),
                "video_playback": "NOT_VERIFIED",
            })
        return {
            "status": "CONNECTED",
            "provider": "Watchmode",
            "region": "US",
            "retrieved_at": _utc(),
            "count": len(events),
            "total_results": payload.get("total_results") if isinstance(payload, dict) else len(events),
            "date_range_limited": payload.get("date_range_limited") if isinstance(payload, dict) else None,
            "events": events,
            "limitations": [
                "Watchmode returns schedules, channel/broadcast metadata, and provider links, not video playback or live scores.",
                "Event destinations and viewing options are separate collections; both are retained.",
                "A service, signup, channel, or information page is not a verified player.",
                "Subscription and location rules still apply; LION does not bypass them.",
            ],
        }
    except httpx.TimeoutException:
        return {"status": "UPSTREAM_TIMEOUT", "events": []}
    except httpx.HTTPStatusError as exc:
        return {"status": "UPSTREAM_ERROR", "http_status": exc.response.status_code, "events": []}
    except (httpx.HTTPError, ValueError):
        return {"status": "UPSTREAM_UNAVAILABLE", "events": []}
