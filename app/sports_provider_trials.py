"""Parallel trial-key verification for LION's three sports-data providers.

Keys are read only from BERGAN environment variables. This module never
returns secrets or treats missing credentials as a successful connection.
"""
from __future__ import annotations

import asyncio
import os
import time
from datetime import datetime, timezone
from typing import Any

import httpx
from fastapi import APIRouter
from app.signal import get_shared_client, signal_request

router = APIRouter(prefix="/api/v1/sports-providers", tags=["sports-provider-trials"])


def _utc() -> str:
    return datetime.now(timezone.utc).isoformat()


async def _probe(
    client: httpx.AsyncClient,
    provider_id: str,
    url: str,
    *,
    headers: dict[str, str] | None = None,
    params: dict[str, str] | None = None,
    configured: bool,
) -> dict[str, Any]:
    if not configured:
        return {
            "provider": provider_id,
            "status": "MISSING_CREDENTIALS",
            "credential_configured": False,
            "authenticated": False,
            "http_status": None,
        }

    started = time.monotonic()
    try:
        response = await signal_request(
            client, "GET", url, headers=headers or {}, params=params or {}
        )
        status_code = response.status_code
        if 200 <= status_code < 300:
            status = "AUTHENTICATED"
            authenticated = True
        elif status_code in (401, 403):
            status = "INVALID_OR_UNAUTHORIZED_KEY"
            authenticated = False
        elif status_code == 429:
            status = "RATE_LIMITED"
            authenticated = True
        else:
            status = "UPSTREAM_OR_ENTITLEMENT_ERROR"
            authenticated = None

        result: dict[str, Any] = {
            "provider": provider_id,
            "status": status,
            "credential_configured": True,
            "authenticated": authenticated,
            "http_status": status_code,
            "latency_ms": round((time.monotonic() - started) * 1000, 2),
            "checked_at": _utc(),
        }
        if provider_id == "the_odds_api":
            result["requests_remaining"] = response.headers.get("x-requests-remaining")
            result["requests_used"] = response.headers.get("x-requests-used")
        return result
    except httpx.TimeoutException:
        return {
            "provider": provider_id, "status": "TIMEOUT",
            "credential_configured": True, "authenticated": None,
            "latency_ms": round((time.monotonic() - started) * 1000, 2),
            "checked_at": _utc(),
        }
    except httpx.HTTPError as exc:
        return {
            "provider": provider_id, "status": "NETWORK_ERROR",
            "credential_configured": True, "authenticated": None,
            "error_type": type(exc).__name__,
            "latency_ms": round((time.monotonic() - started) * 1000, 2),
            "checked_at": _utc(),
        }


@router.get("/catalog")
def sports_provider_catalog() -> dict[str, Any]:
    """Return setup targets and credential readiness without exposing secrets."""
    rows = [
        {
            "id": "sportradar",
            "name": "Sportradar",
            "credential_env": "SPORTRADAR_API_KEY",
            "auth": "x-api-key HTTP header",
            "trial": "30 days; trial quota and product access apply",
            "docs": "https://developer.sportradar.com/getting-started/docs/authentication",
            "credential_configured": bool(os.getenv("SPORTRADAR_API_KEY", "").strip()),
        },
        {
            "id": "sportsdataio",
            "name": "SportsDataIO",
            "credential_env": "SPORTS_DATA_API_KEY",
            "auth": "Ocp-Apim-Subscription-Key HTTP header",
            "trial": "Trial may use scrambled data; Replay provides real historical recordings",
            "docs": "https://sportsdata.io/developers/apis",
            "credential_configured": bool(os.getenv("SPORTS_DATA_API_KEY", "").strip()),
        },
        {
            "id": "the_odds_api",
            "name": "The Odds API",
            "credential_env": "ODDS_API_KEY",
            "auth": "apiKey query parameter",
            "trial": "Free tier: 500 credits/month; historical odds require paid usage",
            "docs": "https://the-odds-api.com/liveapi/guides/v4/",
            "credential_configured": bool(os.getenv("ODDS_API_KEY", "").strip()),
        },
    ]
    return {
        "gateway": "BERGAN",
        "retrieved_at": _utc(),
        "providers": rows,
        "configured_count": sum(1 for row in rows if row["credential_configured"]),
        "provider_count": len(rows),
        "security": "Credentials remain server-side and are never returned.",
    }


@router.get("/verify")
async def verify_sports_providers() -> dict[str, Any]:
    """Verify all three provider credentials concurrently using low-cost endpoints."""
    sportradar_key = os.getenv("SPORTRADAR_API_KEY", "").strip()
    sportsdata_key = os.getenv("SPORTS_DATA_API_KEY", "").strip()
    odds_key = os.getenv("ODDS_API_KEY", "").strip()
    client = get_shared_client()

    checks = await asyncio.gather(
        _probe(
            client, "sportradar",
            "https://api.sportradar.com/nfl/official/trial/v7/en/games/2024/REG/schedule.json",
            headers={"x-api-key": sportradar_key},
            configured=bool(sportradar_key),
        ),
        _probe(
            client, "sportsdataio",
            "https://api.sportsdata.io/v3/nfl/scores/json/AreAnyGamesInProgress",
            headers={"Ocp-Apim-Subscription-Key": sportsdata_key},
            configured=bool(sportsdata_key),
        ),
        _probe(
            client, "the_odds_api",
            "https://api.the-odds-api.com/v4/sports/",
            params={"apiKey": odds_key},
            configured=bool(odds_key),
        ),
    )
    authenticated = sum(1 for item in checks if item["status"] == "AUTHENTICATED")
    return {
        "gateway": "BERGAN",
        "status": "ALL_AUTHENTICATED" if authenticated == 3 else (
            "PARTIALLY_AUTHENTICATED" if authenticated else "AWAITING_CREDENTIALS_OR_VERIFICATION"
        ),
        "checked_at": _utc(),
        "authenticated_count": authenticated,
        "provider_count": len(checks),
        "checks": checks,
        "note": "HTTP authentication does not prove every league/feed is licensed or entitled. Confirm each provider's product permissions and data coverage separately.",
    }
