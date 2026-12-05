"""FastAPI entry point for the LION BERGAN backend."""
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path
import os
import secrets
from fastapi.middleware.cors import CORSMiddleware
from app.config import get_settings
from app.modules import MODULES
from app.routes import router as integration_router
from app.provider_connectivity import router as provider_connectivity_router
from app.gemini import router as gemini_router
from app.sports_agents import router as sports_agents_router
from app.agent_orders import router as agent_orders_router
from app.agent_rewards import router as agent_rewards_router
from app.sports_education import router as sports_education_router
from app.sports_engines import router as sports_engines_router
from app.shared_mission import router as shared_mission_router
from app.football_play_analysis import router as football_play_analysis_router
from app.live_pick_tracking import router as live_pick_tracking_router
from app.coach_patterns import router as coach_patterns_router
from app.player_intelligence import router as player_intelligence_router
from app.broadcasts import router as broadcasts_router, periodic_ingestion_loop
from app.intelligence_pipeline import router as intelligence_pipeline_router
from app.eib_verification import router as eib_verification_router
from app.trade_monitor import router as trade_monitor_router, periodic_trade_monitor_loop
from app.observer_ingestion import router as observer_ingestion_router
from app.shilang import router as shilang_router
from app.sports_provider_trials import router as sports_provider_trials_router
from app.nfl_video_sources import router as nfl_video_sources_router
from contextlib import asynccontextmanager
import asyncio
from datetime import datetime, timezone
import app.signal as signal_engine
from app.signal import open_shared_client, close_shared_client, get_shared_client

settings = get_settings()

@asynccontextmanager
async def lifespan(app: FastAPI):
    await open_shared_client()
    tasks = [
        asyncio.create_task(periodic_ingestion_loop(), name="lion-broadcast-ingestion"),
        asyncio.create_task(periodic_trade_monitor_loop(), name="lion-espn-trade-monitor"),
    ]
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
        for task in tasks:
            try:
                await task
            except asyncio.CancelledError:
                pass
        await close_shared_client()

app = FastAPI(title=settings.app_name, version="0.3.0", description="Private LION BERGAN sports intelligence gateway.", lifespan=lifespan)

@app.middleware("http")
async def owner_only_access(request: Request, call_next):
    """Fail-closed owner-key gate. Only the minimal liveness probe remains public."""
    if request.method == "OPTIONS" or request.url.path in {"/health", "/"} or request.url.path.startswith("/assets/"):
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

STATIC_DIR = Path(__file__).parent / "static"
app.mount("/assets", StaticFiles(directory=STATIC_DIR), name="command-center-assets")

@app.get("/", tags=["command-center"])
def root():
    """Serve the private owner console shell; all operational data remains behind the owner-key gate."""
    return FileResponse(STATIC_DIR / "index.html")

@app.get("/health", tags=["operations"])
def health() -> dict[str, str]:
    return {"status":"ok","service":"bergan"}

@app.get("/api/v1/system/signal", tags=["operations"])
async def connection_signal() -> dict:
    """Probe independent internet paths and report measured connection quality."""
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
    return {
        "signal": "STRONG" if ratio >= 0.8 else ("DEGRADED" if ratio >= 0.4 else "WEAK"),
        "connected_count": connected, "probe_count": len(checks), "success_ratio": round(ratio, 2),
        "retrieved_at": datetime.now(timezone.utc).isoformat(), "checks": checks,
        "host_metrics": signal_engine.host_metrics(),
        "policy": "Independent paths are measured separately; one failed provider is not treated as total internet loss."
    }

@app.get("/api/v1/system/status", tags=["system"])
def system_status() -> dict:
    """Expose safe readiness metadata; never return credential values."""
    current = get_settings()
    return {
        "system":"LION Unified Chat",
        "gateway":"BERGAN",
        "environment":current.environment,
        "integrations":{
            "odds_api_configured":bool(current.odds_api_key),
            "sports_data_api_configured":bool(current.sports_data_api_key),
            "weather_api_configured":bool(current.weather_api_key),
            "openai_api_configured":bool(current.openai_api_key),
            "gemini_api_configured":bool(current.gemini_api_key),
            "watchmode_api_configured":bool(current.watchmode_api_key),
        },
    }

@app.get("/api/v1/system/modules", tags=["system"])
def system_modules() -> dict:
    return {"modules":MODULES}

app.include_router(integration_router)
app.include_router(provider_connectivity_router)
app.include_router(gemini_router)
app.include_router(sports_agents_router)
app.include_router(agent_orders_router)
app.include_router(agent_rewards_router)
app.include_router(sports_education_router)
app.include_router(sports_engines_router)
app.include_router(shared_mission_router)
app.include_router(football_play_analysis_router)
app.include_router(live_pick_tracking_router)
app.include_router(coach_patterns_router)
app.include_router(player_intelligence_router)
app.include_router(broadcasts_router)
app.include_router(intelligence_pipeline_router)
app.include_router(eib_verification_router)
app.include_router(trade_monitor_router)
app.include_router(observer_ingestion_router)
app.include_router(shilang_router)
app.include_router(sports_provider_trials_router)
app.include_router(nfl_video_sources_router)
