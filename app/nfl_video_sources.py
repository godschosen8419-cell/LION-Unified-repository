"""NFL video-source registry and authorization-aware readiness for BERGAN.

NFL+ is a consumer streaming product, not an unrestricted bot API. NFL Films
footage requires an explicit license. NFL Cloud Video access requires provider
approval and credentials. This module deliberately does not scrape, download,
or bypass those controls.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter

router = APIRouter(prefix="/api/v1/nfl-video", tags=["nfl-video-integrations"])


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _set(name: str) -> bool:
    return bool(os.getenv(name, "").strip())


@router.get("/sources")
def nfl_video_sources() -> dict[str, Any]:
    """List approved integration paths and the exact access still required."""
    return {
        "gateway": "BERGAN",
        "retrieved_at": _now(),
        "policy": (
            "Only provider-authorized streams and footage may enter automated "
            "processing. Consumer subscriptions do not imply machine-learning rights."
        ),
        "sources": [
            {
                "id": "nfl_plus",
                "name": "NFL+ Premium",
                "purpose": "Human-accessible live programming and game replays; footage discovery/reference.",
                "integration_type": "consumer_service_not_public_bot_api",
                "website": "https://www.nfl.com/plus",
                "status": "MANUAL_ACCESS_ONLY",
                "requirements": [
                    "Confirm plan and geographic availability",
                    "Obtain written permission and an approved technical delivery method for automated analysis",
                ],
            },
            {
                "id": "nfl_films",
                "name": "NFL Films",
                "purpose": "Licensed historical game footage for computer-vision analysis.",
                "integration_type": "licensed_archive",
                "website": "https://www.nflfilms.com/licensing/",
                "status": "AWAITING_LICENSE",
                "license_reference_configured": _set("NFL_FILMS_LICENSE_REFERENCE"),
                "requirements": [
                    "Execute a license expressly covering AI/ML ingestion, computer vision, storage, derived data, and internal use",
                    "Receive approved footage delivery method, permitted seasons, territories, retention, and usage limits",
                ],
            },
            {
                "id": "nfl_cloud_video",
                "name": "NFL Cloud Video",
                "purpose": "Potential official video API delivery, subject to NFL approval and entitlement.",
                "integration_type": "provider_api_subject_to_approval",
                "website": "https://www.nflcloudvideo.com/",
                "status": "AWAITING_PROVIDER_ACCESS",
                "api_credential_configured": _set("NFL_CLOUD_VIDEO_API_KEY"),
                "requirements": [
                    "Obtain NFL approval and API documentation",
                    "Confirm available endpoints, live/replay rights, rate limits, and AI processing permissions",
                    "Configure the credential only after NFL supplies the supported authentication method",
                ],
            },
            {
                "id": "sportsdataio",
                "name": "SportsDataIO NFL",
                "purpose": "Historical and live structured NFL statistics, schedules, player data, and play-by-play.",
                "integration_type": "existing_backend_data_adapter",
                "website": "https://sportsdata.io/developers/api-documentation/nfl",
                "status": "CREDENTIAL_REQUIRED" if not _set("SPORTS_DATA_API_KEY") else "CREDENTIAL_CONFIGURED_VERIFY_ENTITLEMENT",
                "api_credential_configured": _set("SPORTS_DATA_API_KEY"),
                "credential_env": "SPORTS_DATA_API_KEY",
                "requirements": [
                    "Provide an active SportsDataIO key and confirm NFL historical/live product entitlements",
                    "Verify trial data is not scrambled before using it for model training or evaluation",
                ],
            },
        ],
    }


@router.get("/readiness")
def nfl_video_readiness() -> dict[str, Any]:
    """Return honest readiness flags; credentials alone do not establish licensing."""
    sources = nfl_video_sources()["sources"]
    sports = next(item for item in sources if item["id"] == "sportsdataio")
    films = next(item for item in sources if item["id"] == "nfl_films")
    cloud = next(item for item in sources if item["id"] == "nfl_cloud_video")
    blockers = []
    if not sports["api_credential_configured"]:
        blockers.append("Add SPORTS_DATA_API_KEY to BERGAN's secret environment and verify the NFL product entitlement.")
    if not films["license_reference_configured"]:
        blockers.append("Obtain and record the NFL Films license covering automated AI/ML video processing.")
    if not cloud["api_credential_configured"]:
        blockers.append("Obtain NFL Cloud Video approval, supported authentication details, and credentials.")
    blockers.append("Implement the provider-specific video adapter only after approved API documentation and delivery rights are supplied.")
    blockers.append("Keep scoreboard, final-score graphics, commentary, metadata, filenames, and result-bearing overlays out of prediction-agent inputs.")
    blockers.append("Persist and lock each prediction before a separate evaluator is allowed to access the outcome.")
    ready = bool(sports["api_credential_configured"] and films["license_reference_configured"] and cloud["api_credential_configured"])
    return {
        "gateway": "BERGAN",
        "retrieved_at": _now(),
        "status": "READY_FOR_PROVIDER_VERIFICATION" if ready else "AWAITING_PROVIDER_ACCESS",
        "video_ingestion_enabled": False,
        "blind_learning_policy": "REQUIRED",
        "outcomes_visible_to_prediction_agents": False,
        "sources": {
            "sportsdataio_key_configured": sports["api_credential_configured"],
            "nfl_films_license_reference_configured": films["license_reference_configured"],
            "nfl_cloud_video_key_configured": cloud["api_credential_configured"],
        },
        "blockers": blockers,
        "security": "No credentials or licensed video URLs are returned by this endpoint.",
    }
