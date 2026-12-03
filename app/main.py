"""FastAPI entry point for the LION BERGAN backend."""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.config import get_settings
from app.modules import MODULES
from app.routes import router as integration_router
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
from app.trade_monitor import router as trade_monitor_router, periodic_trade_monitor_loop
from contextlib import asynccontextmanager
import asyncio

settings = get_settings()

@asynccontextmanager
async def lifespan(app: FastAPI):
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

app = FastAPI(title=settings.app_name, version="0.3.0", description="LION BERGAN sports intelligence gateway.", lifespan=lifespan)
if settings.allowed_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

@app.get("/", tags=["operations"])
def root() -> dict[str, str]:
    return {"system":"LION Unified Chat","gateway":"BERGAN","status":"online","health":"/health","documentation":"/docs"}

@app.get("/health", tags=["operations"])
def health() -> dict[str, str]:
    return {"status":"ok","service":"bergan"}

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
        },
    }

@app.get("/api/v1/system/modules", tags=["system"])
def system_modules() -> dict:
    return {"modules":MODULES}

app.include_router(integration_router)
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
app.include_router(trade_monitor_router)
