"""Additive BERGAN provider adapters. No demo data is returned as live."""
import os
import asyncio
from datetime import datetime, timezone
from typing import Any

import httpx
from fastapi import APIRouter, Query

router = APIRouter()

def _utc() -> str:
    return datetime.now(timezone.utc).isoformat()

@router.get("/api/v1/providers/health", tags=["providers"])
@router.get("/v1/providers/health", tags=["providers"], include_in_schema=False)
def providers_health() -> dict[str, Any]:
    configured = {
        "the_odds_api": bool(os.getenv("ODDS_API_KEY")),
        "sportsdataio": bool(os.getenv("SPORTS_DATA_API_KEY")),
        "weatherapi": bool(os.getenv("WEATHER_API_KEY")),
        "openai": bool(os.getenv("OPENAI_API_KEY")),
        "open_meteo": True,
        "noaa_nws": True,
    }
    return {"retrieved_at": _utc(), "providers": [
        {"id": name, "status": "MISSING_CREDENTIALS" if not ready else
         ("AVAILABLE_NO_KEY" if name in {"open_meteo", "noaa_nws"} else "CONFIGURED_NOT_PROBED"),
         "credential_configured": ready}
        for name, ready in configured.items()
    ], "note": "Configured credentials are not proof of a successful provider request."}

@router.get("/api/v1/market/events", tags=["markets"])
@router.get("/v1/market/events", tags=["markets"], include_in_schema=False)
async def market_events(
    sport: str = Query("americanfootball_nfl", min_length=3, max_length=80),
    sports: str | None = Query(default=None, max_length=500,
                               description="Comma-separated Odds API sport keys; overrides sport"),
    regions: str = Query("us", min_length=2, max_length=40),
    markets: str = Query("h2h,spreads,totals", min_length=2, max_length=100),
) -> dict[str, Any]:
    """Fetch real bookmaker markets for one or more sports; never label empty/demo data live."""
    key = os.getenv("ODDS_API_KEY", "").strip()
    now = _utc()
    if not key:
        return {"status": "MISSING_CREDENTIALS", "provider": "the_odds_api",
                "events": [], "sports": [], "retrieved_at": now, "is_live": False}

    sport_keys = list(dict.fromkeys(
        item.strip() for item in (sports.split(",") if sports else [sport]) if item.strip()
    ))
    if not sport_keys:
        return {"status": "INVALID_SPORT_LIST", "provider": "the_odds_api",
                "events": [], "retrieved_at": now, "is_live": False}

    async def fetch_one(client: httpx.AsyncClient, sport_key: str) -> dict[str, Any]:
        url = f"https://api.the-odds-api.com/v4/sports/{sport_key}/odds/"
        try:
            response = await client.get(url, params={
                "apiKey": key, "regions": regions, "markets": markets, "oddsFormat": "american"
            })
            if response.status_code == 401:
                return {"sport": sport_key, "status": "INVALID_CREDENTIALS", "events": []}
            if response.status_code == 429:
                return {"sport": sport_key, "status": "RATE_LIMITED", "events": []}
            if response.status_code >= 500:
                return {"sport": sport_key, "status": "UPSTREAM_ERROR", "events": []}
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, list):
                return {"sport": sport_key, "status": "INVALID_PROVIDER_PAYLOAD", "events": []}
            return {"sport": sport_key, "status": "CONNECTED", "events": payload,
                    "requests_remaining": response.headers.get("x-requests-remaining")}
        except httpx.TimeoutException:
            return {"sport": sport_key, "status": "TIMEOUT", "events": []}
        except (httpx.HTTPError, ValueError):
            return {"sport": sport_key, "status": "FAILED", "events": []}

    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(12.0, connect=4.0)) as client:
            results = await asyncio.gather(*(fetch_one(client, item) for item in sport_keys))
        events = []
        for result in results:
            for event in result["events"]:
                if isinstance(event, dict):
                    events.append({**event, "sport_key": result["sport"]})
        connected = [item for item in results if item["status"] == "CONNECTED"]
        status = "CONNECTED" if connected else (
            "MISSING_CREDENTIALS" if all(x["status"] == "INVALID_CREDENTIALS" for x in results)
            else "DEGRADED"
        )
        return {
            "status": status, "provider": "the_odds_api", "sports": sport_keys,
            "sport_results": [{k: v for k, v in item.items() if k != "events"} for item in results],
            "events": events, "event_count": len(events), "retrieved_at": _utc(),
            "is_live": bool(connected), "markets_requested": markets,
            "requests_remaining": next((x.get("requests_remaining") for x in reversed(results)
                                        if x.get("requests_remaining") is not None), None),
        }
    except Exception:
        # Do not leak credentials, request URLs, or upstream response bodies.
        return {"status": "FAILED", "provider": "the_odds_api", "sports": sport_keys,
                "events": [], "retrieved_at": now, "is_live": False}

@router.get("/api/v1/weather/current", tags=["weather"])
@router.get("/v1/weather/current", tags=["weather"], include_in_schema=False)
async def current_weather(
    latitude: float = Query(..., ge=-90, le=90),
    longitude: float = Query(..., ge=-180, le=180),
) -> dict[str, Any]:
    now = _utc()
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(10.0, connect=4.0)) as client:
            response = await client.get("https://api.open-meteo.com/v1/forecast", params={
                "latitude": latitude, "longitude": longitude,
                "current": "temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m,weather_code",
                "timezone": "UTC"
            })
        response.raise_for_status()
        return {"status": "CONNECTED", "provider": "open_meteo", "data": response.json(),
                "retrieved_at": _utc(), "is_live": True}
    except (httpx.HTTPError, ValueError):
        return {"status": "DEGRADED", "provider": "open_meteo", "data": None,
                "retrieved_at": now, "is_live": False}

@router.post("/api/v1/bergan/evaluate", tags=["bergan"])
@router.post("/v1/bergan/evaluate", tags=["bergan"], include_in_schema=False)
def bergan_evaluate(payload: dict[str, Any]) -> dict[str, Any]:
    return {"status": "FOUNDATION_ONLY", "gateway": "BERGAN", "accepted": True,
            "prediction": None, "message": "No remote predictive model is configured in this service.",
            "retrieved_at": _utc()}


@router.get("/api/v1/providers/verify", tags=["providers"])
async def verify_providers() -> dict[str, Any]:
    """Test the stored credentials against low-cost provider identity/catalog endpoints."""
    checks: list[dict[str, Any]] = []
    odds_key = os.getenv("ODDS_API_KEY", "").strip()
    if not odds_key:
        checks.append({"id": "the_odds_api", "status": "MISSING_CREDENTIALS", "authenticated": False})
    else:
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(12.0, connect=5.0)) as client:
                response = await client.get("https://api.the-odds-api.com/v4/sports/", params={"apiKey": odds_key})
            if response.status_code == 200:
                checks.append({"id": "the_odds_api", "status": "CONNECTED", "authenticated": True,
                               "http_status": 200, "requests_remaining": response.headers.get("x-requests-remaining")})
            elif response.status_code == 401:
                checks.append({"id": "the_odds_api", "status": "INVALID_CREDENTIALS", "authenticated": False, "http_status": 401})
            elif response.status_code == 429:
                checks.append({"id": "the_odds_api", "status": "RATE_LIMITED", "authenticated": True, "http_status": 429})
            else:
                checks.append({"id": "the_odds_api", "status": "UPSTREAM_ERROR", "authenticated": False, "http_status": response.status_code})
        except httpx.TimeoutException:
            checks.append({"id": "the_odds_api", "status": "TIMEOUT", "authenticated": False})
        except httpx.HTTPError:
            checks.append({"id": "the_odds_api", "status": "NETWORK_ERROR", "authenticated": False})

    sports_key = os.getenv("SPORTS_DATA_API_KEY", "").strip()
    if not sports_key:
        checks.append({"id": "sportsdataio", "status": "MISSING_CREDENTIALS", "authenticated": False})
    else:
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(12.0, connect=5.0)) as client:
                response = await client.get(
                    "https://api.sportsdata.io/v3/nfl/scores/json/AreAnyGamesInProgress",
                    headers={"Ocp-Apim-Subscription-Key": sports_key})
            if response.status_code == 200:
                checks.append({"id": "sportsdataio", "status": "CONNECTED", "authenticated": True,
                               "http_status": 200, "response_type": "boolean"})
            elif response.status_code in (401, 403):
                checks.append({"id": "sportsdataio", "status": "INVALID_OR_UNAUTHORIZED_KEY",
                               "authenticated": False, "http_status": response.status_code})
            elif response.status_code == 429:
                checks.append({"id": "sportsdataio", "status": "RATE_LIMITED", "authenticated": True, "http_status": 429})
            else:
                checks.append({"id": "sportsdataio", "status": "UPSTREAM_ERROR", "authenticated": False, "http_status": response.status_code})
        except httpx.TimeoutException:
            checks.append({"id": "sportsdataio", "status": "TIMEOUT", "authenticated": False})
        except httpx.HTTPError:
            checks.append({"id": "sportsdataio", "status": "NETWORK_ERROR", "authenticated": False})
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not gemini_key:
        checks.append({"id": "google_gemini", "status": "MISSING_CREDENTIALS", "authenticated": False})
    else:
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(12.0, connect=5.0)) as client:
                response = await client.get(
                    "https://generativelanguage.googleapis.com/v1beta/models",
                    headers={"X-goog-api-key": gemini_key})
            if response.status_code == 200:
                checks.append({"id": "google_gemini", "status": "CONNECTED",
                               "authenticated": True, "http_status": 200,
                               "verification": "models_catalog_read"})
            elif response.status_code in (401, 403):
                checks.append({"id": "google_gemini", "status": "INVALID_OR_UNAUTHORIZED_KEY",
                               "authenticated": False, "http_status": response.status_code})
            elif response.status_code == 429:
                checks.append({"id": "google_gemini", "status": "RATE_LIMITED",
                               "authenticated": True, "http_status": 429})
            else:
                checks.append({"id": "google_gemini", "status": "UPSTREAM_ERROR",
                               "authenticated": False, "http_status": response.status_code})
        except httpx.TimeoutException:
            checks.append({"id": "google_gemini", "status": "TIMEOUT", "authenticated": False})
        except httpx.HTTPError:
            checks.append({"id": "google_gemini", "status": "NETWORK_ERROR", "authenticated": False})

    return {"retrieved_at": _utc(), "checks": checks,
            "all_authenticated": bool(checks) and all(x.get("authenticated") for x in checks),
            "note": "HTTP 200 confirms provider authentication only; a separate generation request is required to verify model inference."}

