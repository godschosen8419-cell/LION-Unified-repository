"""FastAPI entry point for the LION BERGAN backend."""
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
import os
import secrets
from contextlib import asynccontextmanager
import asyncio
from fastapi.middleware.cors import CORSMiddleware
from app.config import get_settings
from app.modules import MODULES
from app.routes import router as integration_router
import app.signal as signal_engine
from app.signal import open_shared_client, close_shared_client, get_shared_client
import httpx
from datetime import datetime, timezone
from app.weather import router as weather_router
from app.sports_agents import router as sports_agents_router
from app.broadcasts import router as broadcasts_router, periodic_ingestion_loop

settings = get_settings()

@asynccontextmanager
async def lifespan(app: FastAPI):
    await open_shared_client()
    ingestion_task = asyncio.create_task(periodic_ingestion_loop())
    try:
        yield
    finally:
        ingestion_task.cancel()
        try:
            await ingestion_task
        except asyncio.CancelledError:
            pass
        await close_shared_client()

app = FastAPI(title=settings.app_name, version="0.2.0", description="Private BERGAN gateway for owner-operated LION Unified Chat.", lifespan=lifespan)

@app.middleware("http")
async def owner_only_access(request: Request, call_next):
    """Fail-closed owner-key gate. Only the minimal liveness probe remains public."""
    if request.method == "OPTIONS" or request.url.path == "/health":
        return await call_next(request)
    owner_key = os.getenv("LION_OWNER_ACCESS_KEY", "").strip()
    if not owner_key:
        return JSONResponse(
            status_code=503,
            content={"detail": "Private access is not configured. Set LION_OWNER_ACCESS_KEY in the backend environment."},
        )
    supplied_key = request.headers.get("X-LION-OWNER-KEY", "")
    if not supplied_key or not secrets.compare_digest(supplied_key, owner_key):
        return JSONResponse(status_code=401, content={"detail": "Owner authentication required."})
    return await call_next(request)
if settings.allowed_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-LION-OWNER-KEY"],
    )

@app.get("/", tags=["operations"])
def root() -> dict[str, str]:
    return {
        "system": "LION Unified Chat",
        "gateway": "BERGAN",
        "status": "online",
        "health": "/health",
        "documentation": "/docs",
    }

@app.get("/api/v1/system/signal", tags=["operations"])
async def connection_signal() -> dict:
    """Probe independent network paths and report measured connection health."""
    targets = [
        ("cloudflare", "https://www.cloudflare.com/cdn-cgi/trace"),
        ("google", "https://www.google.com/generate_204"),
        ("github", "https://api.github.com/zen"),
        ("open_meteo", "https://api.open-meteo.com/v1/forecast?latitude=36.1699&longitude=-115.1398&current=temperature_2m"),
        ("espn", "https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard"),
    ]
    client = get_shared_client()
    checks = await asyncio.gather(*(signal_engine.probe(client, name, url) for name, url in targets))
    connected = sum(1 for item in checks if item["status"] == "CONNECTED")
    ratio = connected / len(checks)
    signal = "STRONG" if ratio >= 0.8 else ("DEGRADED" if ratio >= 0.4 else "WEAK")
    return {"signal": signal, "connected_count": connected, "probe_count": len(checks),
            "success_ratio": round(ratio, 2), "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "checks": checks, "host_metrics": signal_engine.host_metrics(),
            "policy": "Independent routes are measured separately; no single failed provider is treated as total internet loss."}

@app.get("/health", tags=["operations"])
def health() -> dict[str, str]:
    return {"status": "ok", "service": "bergan"}

@app.get("/api/v1/system/status", tags=["system"])
def system_status() -> dict:
    """Expose safe readiness metadata; never return credential values."""
    current = get_settings()
    return {
        "system": "LION Unified Chat",
        "gateway": "BERGAN",
        "environment": current.environment,
        "integrations": {
            "odds_api_configured": bool(current.odds_api_key),
            "sports_data_api_configured": bool(current.sports_data_api_key),
            "weather_api_configured": bool(current.weather_api_key),
            "openai_api_configured": bool(current.openai_api_key),
            "gemini_api_configured": bool(current.gemini_api_key),
        },
    }

@app.get("/api/v1/system/modules", tags=["system"])
def system_modules() -> dict:
    return {"modules": MODULES}

app.include_router(integration_router)
app.include_router(weather_router)
app.include_router(sports_agents_router)
app.include_router(broadcasts_router)
