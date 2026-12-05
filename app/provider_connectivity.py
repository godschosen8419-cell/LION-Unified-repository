"""BERGAN provider directory and live outbound connectivity checks.

This module gives BERGAN explicit provider destinations, authentication guidance,
and real network probes. It never returns credential values or labels an
unconfigured provider as connected.
"""
from __future__ import annotations

import asyncio
import hashlib
import os
import time
from datetime import datetime, timezone
from typing import Any

import httpx
from fastapi import APIRouter

from app.signal import get_shared_client, signal_request

router = APIRouter(prefix="/api/v1/providers", tags=["providers-connectivity"])


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


# Provider destinations and auth requirements live in code so BERGAN can
# discover how to reach a service without a human supplying endpoint URLs.
PROVIDERS: list[dict[str, Any]] = [
    {
        "id": "open_meteo", "name": "Open-Meteo", "category": "weather",
        "base_url": "https://api.open-meteo.com/v1/forecast",
        "probe_url": "https://api.open-meteo.com/v1/forecast?latitude=36.1699&longitude=-115.1398&current=temperature_2m",
        "auth": "none", "credential_env": None, "free_access": "Non-commercial free tier; attribution required",
        "docs_url": "https://open-meteo.com/en/docs",
    },
    {
        "id": "noaa_nws", "name": "National Weather Service", "category": "weather",
        "base_url": "https://api.weather.gov", "probe_url": "https://api.weather.gov/points/36.1699,-115.1398",
        "auth": "none; identifying User-Agent", "credential_env": None,
        "free_access": "Free public U.S. government data",
        "docs_url": "https://www.weather.gov/documentation/services-web-api",
    },
    {
        "id": "met_norway", "name": "MET Norway", "category": "weather",
        "base_url": "https://api.met.no/weatherapi/locationforecast/2.0/compact",
        "probe_url": "https://api.met.no/weatherapi/locationforecast/2.0/compact?lat=36.1699&lon=-115.1398",
        "auth": "none; identifying User-Agent", "credential_env": None,
        "free_access": "Public API; follow provider identification and fair-use rules",
        "docs_url": "https://api.met.no/doc/TermsOfService",
    },
    {
        "id": "espn_scoreboard", "name": "ESPN scoreboard", "category": "sports",
        "base_url": "https://site.api.espn.com/apis/site/v2/sports",
        "probe_url": "https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard",
        "auth": "none for current public endpoint", "credential_env": None,
        "free_access": "Public endpoint; no formal commercial data entitlement implied",
        "docs_url": "https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard",
    },
    {
        "id": "the_odds_api", "name": "The Odds API", "category": "sports_odds",
        "base_url": "https://api.the-odds-api.com/v4",
        "auth": "API key query parameter", "credential_env": "ODDS_API_KEY",
        "free_access": "Limited free quota; sport and market coverage depend on plan",
        "docs_url": "https://the-odds-api.com/liveapi/guides/v4/",
    },
    {
        "id": "sportsapi_app", "name": "SportsAPI.app", "category": "sports_data",
        "base_url": "https://api.sportsapi.app/v2",
        "probe_url": "https://api.sportsapi.app/v2/sports",
        "auth": "Bearer token", "credential_env": "SPORTSAPI_API_KEY",
        "free_access": "Free tier is for evaluation, testing and development; commercial production requires a paid plan",
        "docs_url": "https://sportsapi.app/docs",
    },
    {
        "id": "sportsdataio", "name": "SportsDataIO", "category": "sports_data",
        "base_url": "https://api.sportsdata.io/v3",
        "auth": "Ocp-Apim-Subscription-Key header", "credential_env": "SPORTS_DATA_API_KEY",
        "free_access": "Trial access may be scrambled; accurate live production data is generally paid",
        "docs_url": "https://sportsdata.io/developers",
    },
    {
        "id": "weather_company", "name": "The Weather Company", "category": "weather",
        "base_url": "https://api.weather.com/v3",
        "auth": "API key query parameter", "credential_env": "WEATHER_API_KEY",
        "free_access": "Plan and entitlement dependent",
        "docs_url": "https://www.ibm.com/products/environmental-intelligence-suite",
    },
    {
        "id": "gemini", "name": "Google Gemini", "category": "ai",
        "base_url": "https://generativelanguage.googleapis.com/v1beta",
        "auth": "x-goog-api-key header", "credential_env": "GEMINI_API_KEY",
        "free_access": "Selected models have a free tier with rate limits",
        "docs_url": "https://ai.google.dev/gemini-api/docs",
    },
    {
        "id": "openai", "name": "OpenAI API", "category": "ai",
        "base_url": "https://api.openai.com/v1",
        "auth": "Bearer token", "credential_env": "OPENAI_API_KEY",
        "free_access": "API usage is billed separately; eligible credits may apply",
        "docs_url": "https://platform.openai.com/docs",
    },
    {
        "id": "watchmode", "name": "Watchmode", "category": "media",
        "base_url": "https://api.watchmode.com/v1",
        "auth": "API key query parameter", "credential_env": "WATCHMODE_API_KEY",
        "free_access": "Limited non-commercial developer tier",
        "docs_url": "https://api.watchmode.com/",
    },
]


def _configured(env_name: str | None) -> bool:
    return bool(os.getenv(env_name, "").strip()) if env_name else True


@router.get("/catalog")
def provider_catalog() -> dict[str, Any]:
    """Return destinations and setup instructions, never secret values."""
    rows = []
    for provider in PROVIDERS:
        rows.append({
            **provider,
            "credential_configured": _configured(provider["credential_env"]),
            "connection_method": "BERGAN shared outbound HTTPS transport",
        })
    return {
        "gateway": "BERGAN",
        "retrieved_at": _now(),
        "provider_count": len(rows),
        "providers": rows,
        "security": "Credentials are read from backend environment variables and are never returned.",
    }


async def _check(client: httpx.AsyncClient, provider: dict[str, Any]) -> dict[str, Any]:
    env_name = provider["credential_env"]
    key = os.getenv(env_name, "").strip() if env_name else ""
    base = {
        "id": provider["id"], "name": provider["name"], "host": httpx.URL(provider["base_url"]).host,
        "credential_configured": bool(key) if env_name else True,
        "auth_method": provider["auth"],
    }
    if env_name and not key:
        return {**base, "status": "MISSING_CREDENTIALS", "reachable": None,
                "authenticated": False, "http_status": None, "latency_ms": None}
    url = provider["probe_url"]
    headers: dict[str, str] = {}
    params: dict[str, str] = {}
    if provider["id"] == "noaa_nws":
        headers["User-Agent"] = "LION-BERGAN/1.0 (provider-connectivity)"
    elif provider["id"] == "met_norway":
        headers["User-Agent"] = "LION-BERGAN/1.0 contact=ops@lion.local"
    elif provider["id"] == "the_odds_api":
        params["apiKey"] = key
    elif provider["id"] == "sportsapi_app":
        headers["Authorization"] = "Bearer " + key
    elif provider["id"] == "sportsdataio":
        headers["Ocp-Apim-Subscription-Key"] = key
        url = "https://api.sportsdata.io/v3/nfl/scores/json/AreAnyGamesInProgress"
    elif provider["id"] == "weather_company":
        params["apiKey"] = key
        params.update({"geocode": "36.1699,-115.1398", "language": "en-US", "units": "e", "format": "json"})
        url = "https://api.weather.com/v3/wx/observations/current"
    elif provider["id"] == "gemini":
        headers["x-goog-api-key"] = key
        url = "https://generativelanguage.googleapis.com/v1beta/models"
    elif provider["id"] == "openai":
        headers["Authorization"] = "Bearer " + key
        url = "https://api.openai.com/v1/models"
    elif provider["id"] == "watchmode":
        params["apiKey"] = key
        url = "https://api.watchmode.com/v1/sources/"

    started = time.monotonic()
    try:
        response = await signal_request(client, "GET", url, headers=headers, params=params)
        elapsed = round((time.monotonic() - started) * 1000, 2)
        authenticated: bool | None = None
        if env_name:
            authenticated = response.status_code not in (401, 403)
        if response.status_code == 429:
            status = "RATE_LIMITED"
        elif response.status_code in (401, 403):
            status = "INVALID_CREDENTIALS"
        elif 200 <= response.status_code < 300:
            status = "CONNECTED"
        elif response.status_code >= 500:
            status = "UPSTREAM_ERROR"
        else:
            status = "HTTP_ERROR"
        digest = hashlib.sha256(response.content).hexdigest() if 200 <= response.status_code < 300 else None
        return {
            **base, "status": status, "reachable": True,
            "authenticated": authenticated, "http_status": response.status_code,
            "latency_ms": elapsed, "content_type": response.headers.get("content-type"),
            "payload_sha256": digest, "payload_bytes": len(response.content),
            "retrieved_at": _now(),
        }
    except httpx.TimeoutException:
        return {**base, "status": "TIMEOUT", "reachable": False,
                "authenticated": False if env_name else None, "http_status": None,
                "latency_ms": round((time.monotonic() - started) * 1000, 2)}
    except httpx.HTTPError as exc:
        return {**base, "status": "NETWORK_ERROR", "reachable": False,
                "authenticated": False if env_name else None, "http_status": None,
                "error_type": type(exc).__name__,
                "latency_ms": round((time.monotonic() - started) * 1000, 2)}


@router.get("/connectivity")
async def provider_connectivity() -> dict[str, Any]:
    """Actively contact every catalogued provider and report measured outcomes."""
    client = get_shared_client()
    results = await asyncio.gather(*(_check(client, item) for item in PROVIDERS))
    connected = sum(1 for item in results if item["status"] == "CONNECTED")
    return {
        "gateway": "BERGAN", "retrieved_at": _now(),
        "status": "CONNECTED" if connected else "DEGRADED",
        "connected_count": connected, "provider_count": len(results),
        "providers": results,
        "note": "CONNECTED means a real HTTPS request returned 2xx. For credentialed providers, authenticated means no 401/403 was returned; data entitlement and accuracy still require separate validation.",
    }
