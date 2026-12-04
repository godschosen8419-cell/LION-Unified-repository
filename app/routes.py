"""Additive BERGAN provider adapters. No demo data is returned as live."""
import asyncio
import os
from datetime import datetime, timezone
from typing import Any

import httpx
from app.signal import signal_request, get_shared_client, probe
from fastapi import APIRouter, Query

router = APIRouter()

def _utc() -> str:
    return datetime.now(timezone.utc).isoformat()

@router.get("/api/v1/providers/health", tags=["providers"])
@router.get("/v1/providers/health", tags=["providers"], include_in_schema=False)
async def providers_health() -> dict[str, Any]:
    """Actively probe public and credentialed providers; config alone is not connectivity."""
    client = get_shared_client()
    checks = [
        ("open_meteo", "https://api.open-meteo.com/v1/forecast?latitude=36.1699&longitude=-115.1398&current=temperature_2m", {}),
        ("noaa_nws", "https://api.weather.gov/points/36.1699,-115.1398", {"headers":{"User-Agent":"LION-BERGAN/1.0"}}),
        ("met_norway", "https://api.met.no/weatherapi/locationforecast/2.0/compact?lat=36.1699&lon=-115.1398", {"headers":{"User-Agent":"LION-BERGAN/1.0"}}),
        ("espn_scoreboard", "https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard", {}),
    ]
    optional = []
    odds = os.getenv("ODDS_API_KEY", "").strip()
    sportsdata = os.getenv("SPORTS_DATA_API_KEY", "").strip()
    weather = os.getenv("WEATHER_API_KEY", "").strip()
    openai = os.getenv("OPENAI_API_KEY", "").strip()
    gemini = os.getenv("GEMINI_API_KEY", "").strip()
    if odds:
        optional.append(("the_odds_api","https://api.the-odds-api.com/v4/sports/?apiKey="+odds,{}))
    if sportsdata:
        optional.append(("sportsdataio","https://api.sportsdata.io/v3/nfl/scores/json/AreAnyGamesInProgress",{"headers":{"Ocp-Apim-Subscription-Key":sportsdata}}))
    if weather:
        optional.append(("weather_company","https://api.weather.com/v3/wx/observations/current?geocode=36.1699%2C-115.1398&language=en-US&units=e&format=json&apiKey="+weather,{}))
    if openai:
        optional.append(("openai","https://api.openai.com/v1/models",{"headers":{"Authorization":"Bearer "+openai}}))
    if gemini:
        optional.append(("gemini","https://generativelanguage.googleapis.com/v1beta/models",{"headers":{"x-goog-api-key":gemini}}))
    all_checks = checks + optional
    results = await asyncio.gather(*(probe(client,name,url,**kwargs) for name,url,kwargs in all_checks))
    by_name = {item["name"]:item for item in results}
    credential_flags = {
        "the_odds_api":bool(odds),"sportsdataio":bool(sportsdata),"weather_company":bool(weather),
        "openai":bool(openai),"gemini":bool(gemini),
    }
    providers = []
    for name,_,_ in checks:
        result=by_name[name]
        providers.append({"id":name,"credential_configured":True,**result})
    for name in ("the_odds_api","sportsdataio","weather_company","openai","gemini"):
        if credential_flags[name]:
            providers.append({"id":name,"credential_configured":True,**by_name[name]})
        else:
            providers.append({"id":name,"credential_configured":False,"status":"MISSING_CREDENTIALS",
                              "host":None,"latency_ms":None})
    connected=sum(1 for item in providers if item["status"]=="CONNECTED")
    return {"status":"CONNECTED" if connected else "DEGRADED","retrieved_at":_utc(),
            "connected_count":connected,"provider_count":len(providers),"providers":providers,
            "note":"CONNECTED means the provider endpoint answered this probe; credentials and a successful probe do not guarantee full product entitlement or feed coverage."}

@router.get("/api/v1/market/events", tags=["markets"])
@router.get("/v1/market/events", tags=["markets"], include_in_schema=False)
async def market_events(
    sport: str = Query("americanfootball_nfl", min_length=3, max_length=80),
    regions: str = Query("us", min_length=2, max_length=40),
    markets: str = Query("h2h,spreads,totals", min_length=2, max_length=100),
) -> dict[str, Any]:
    key = os.getenv("ODDS_API_KEY", "").strip()
    now = _utc()
    if not key:
        return {"status": "MISSING_CREDENTIALS", "provider": "the_odds_api",
                "events": [], "retrieved_at": now, "is_live": False}
    url = f"https://api.the-odds-api.com/v4/sports/{sport}/odds/"
    try:
        client = get_shared_client()
        response = await signal_request(client, "GET", url, params={
                "apiKey": key, "regions": regions, "markets": markets, "oddsFormat": "american"
            })
        if response.status_code == 401:
            status = "FAILED"
        elif response.status_code == 429:
            status = "RATE_LIMITED"
        elif response.status_code >= 500:
            status = "DEGRADED"
        else:
            response.raise_for_status()
            return {"status": "CONNECTED", "provider": "the_odds_api",
                    "events": response.json(), "retrieved_at": _utc(), "is_live": True,
                    "requests_remaining": response.headers.get("x-requests-remaining")}
        return {"status": status, "provider": "the_odds_api", "events": [],
                "retrieved_at": _utc(), "is_live": False, "upstream_http_status": response.status_code}
    except httpx.TimeoutException:
        return {"status": "DEGRADED", "provider": "the_odds_api", "events": [],
                "retrieved_at": now, "is_live": False, "error": "upstream_timeout"}
    except (httpx.HTTPError, ValueError):
        return {"status": "FAILED", "provider": "the_odds_api", "events": [],
                "retrieved_at": now, "is_live": False, "error": "upstream_request_failed"}

@router.get("/api/v1/weather/current", tags=["weather"])
@router.get("/v1/weather/current", tags=["weather"], include_in_schema=False)
async def current_weather(
    latitude: float = Query(..., ge=-90, le=90),
    longitude: float = Query(..., ge=-180, le=180),
) -> dict[str, Any]:
    now = _utc()
    try:
        client = get_shared_client()
            response = await signal_request(client, "GET", "https://api.open-meteo.com/v1/forecast", params={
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
