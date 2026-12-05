"""Authenticated SportsAPI.app adapter for BERGAN."""
from __future__ import annotations
import hashlib
import os
from datetime import datetime, timezone
from typing import Any
import httpx
from fastapi import APIRouter, HTTPException, Query
from app.signal import get_shared_client, signal_request

router = APIRouter(prefix="/api/v1/sportsapi", tags=["sportsapi-provider"])
BASE_URL = "https://api.sportsapi.app/v2"

def _utc() -> str:
    return datetime.now(timezone.utc).isoformat()

def _api_key() -> str:
    return os.getenv("SPORTSAPI_API_KEY", "").strip()

@router.get("/status")
def sportsapi_status() -> dict[str, Any]:
    configured = bool(_api_key())
    return {
        "provider": "SportsAPI.app",
        "status": "READY_TO_PROBE" if configured else "MISSING_CREDENTIALS",
        "credential_configured": configured,
        "credential_env": "SPORTSAPI_API_KEY",
        "auth_method": "Authorization: Bearer",
        "base_url": BASE_URL,
        "retrieved_at": _utc(),
    }

async def _get(path: str, params: dict[str, str] | None = None) -> tuple[Any, int, str, int]:
    key = _api_key()
    if not key:
        raise HTTPException(status_code=503, detail={
            "provider": "SportsAPI.app", "status": "MISSING_CREDENTIALS",
            "required_environment_variable": "SPORTSAPI_API_KEY",
        })
    url = f"{BASE_URL}/{path.lstrip('/')}"
    try:
        response = await signal_request(
            get_shared_client(), "GET", url,
            headers={"Authorization": f"Bearer {key}", "Accept": "application/json"},
            params=params or {},
        )
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="SportsAPI.app request timed out")
    except httpx.HTTPError:
        raise HTTPException(status_code=502, detail="SportsAPI.app network request failed")
    if response.status_code in (401, 403):
        raise HTTPException(status_code=502, detail={
            "provider": "SportsAPI.app", "status": "AUTHENTICATION_OR_ENTITLEMENT_FAILED",
            "upstream_http_status": response.status_code,
        })
    if response.status_code == 429:
        raise HTTPException(status_code=503, detail={
            "provider": "SportsAPI.app", "status": "RATE_LIMITED",
            "retry_after": response.headers.get("Retry-After"),
        })
    if not 200 <= response.status_code < 300:
        raise HTTPException(status_code=502, detail={
            "provider": "SportsAPI.app", "status": "UPSTREAM_ERROR",
            "upstream_http_status": response.status_code,
        })
    try:
        return response.json(), response.status_code, url, len(response.content)
    except ValueError:
        raise HTTPException(status_code=502, detail="SportsAPI.app returned invalid JSON")

def _result(payload: Any, status: int, url: str, size: int, sport: str | None = None) -> dict[str, Any]:
    body = payload if isinstance(payload, dict) else {"data": payload}
    result = {
        "status": "CONNECTED", "provider": "SPORTSAPI_APP",
        "http_status": status, "source_url": url, "retrieved_at": _utc(),
        "payload_sha256": hashlib.sha256(str(payload).encode("utf-8")).hexdigest(),
        "payload_bytes": size, "data": body.get("data", []), "meta": body.get("meta"),
        "verification": {
            "provider_identity": "AUTHENTICATED_PROVIDER_RESPONSE",
            "independent_corroboration": "NOT_PERFORMED", "trusted_release": False,
        },
    }
    if sport is not None:
        result["sport"] = sport
    return result

@router.get("/sports")
async def sports_catalog() -> dict[str, Any]:
    payload, status, url, size = await _get("sports")
    return _result(payload, status, url, size)

@router.get("/livescores")
async def live_scores(
    sport: str = Query(default="football", min_length=2, max_length=40, pattern=r"^[a-z0-9-]+$"),
) -> dict[str, Any]:
    payload, status, url, size = await _get("livescores", {"sport": sport})
    return _result(payload, status, url, size, sport)
