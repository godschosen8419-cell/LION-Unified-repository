"""Fail-closed application authentication for BERGAN API routes."""
from __future__ import annotations

import hmac
import os

from fastapi import Request
from fastapi.responses import JSONResponse


PUBLIC_PATHS = {"/", "/health", "/docs", "/redoc", "/openapi.json"}


async def require_application_token(request: Request, call_next):
    """Protect API routes with a server-configured bearer token.

    Health/docs remain available for platform diagnostics. All /api/* routes
    require Authorization: Bearer <BERGAN_API_TOKEN>. Missing or weak server
    configuration fails closed with 503; invalid/missing client tokens get 401.
    """
    if request.method == "OPTIONS" or request.url.path in PUBLIC_PATHS:
        return await call_next(request)

    if not request.url.path.startswith("/api/"):
        return await call_next(request)

    expected = os.getenv("BERGAN_API_TOKEN", "").strip()
    if len(expected) < 32:
        return JSONResponse(
            status_code=503,
            content={"detail": "BERGAN application authentication is not configured"},
            headers={"Cache-Control": "no-store"},
        )

    scheme, _, supplied = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not supplied or not hmac.compare_digest(supplied, expected):
        return JSONResponse(
            status_code=401,
            content={"detail": "Valid BERGAN bearer token required"},
            headers={"WWW-Authenticate": "Bearer", "Cache-Control": "no-store"},
        )

    return await call_next(request)
