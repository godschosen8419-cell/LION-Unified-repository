"""Three-agent sports observation pipeline for BERGAN.

This is an additive API foundation. It does not scrape broadcasts or claim to
watch video. Trusted source adapters must submit timestamped observations.
The in-memory report cache is intentionally temporary until persistent storage
is wired into the existing LION data layer.
"""
from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
from typing import Any, Literal
from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator

router = APIRouter(prefix="/api/v1/sports", tags=["sports-agents"])
_REPORTS: deque[dict[str, Any]] = deque(maxlen=200)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _parse_time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamp must include a timezone")
    return parsed.astimezone(timezone.utc)


class SportsObservation(BaseModel):
    event_id: str = Field(min_length=1, max_length=160)
    sport: str = Field(min_length=2, max_length=60)
    league: str = Field(min_length=2, max_length=60)
    home_team: str = Field(min_length=1, max_length=120)
    away_team: str = Field(min_length=1, max_length=120)
    source_name: str = Field(min_length=1, max_length=120)
    source_url: str = Field(min_length=8, max_length=1000)
    source_type: Literal["official_api", "official_stream_metadata", "public_scoreboard", "manual"]
    observed_at: str
    game_status: Literal["scheduled", "in_progress", "halftime", "final", "unknown"] = "unknown"
    game_clock: str | None = Field(default=None, max_length=40)
    period: str | None = Field(default=None, max_length=40)
    home_score: float | None = Field(default=None, ge=0)
    away_score: float | None = Field(default=None, ge=0)
    statistics: dict[str, float] = Field(default_factory=dict)
    play_description: str | None = Field(default=None, max_length=2000)
    raw_reference: str | None = Field(default=None, max_length=1000)

    @field_validator("observed_at")
    @classmethod
    def validate_observed_at(cls, value: str) -> str:
        _parse_time(value)
        return value

    @field_validator("statistics")
    @classmethod
    def validate_statistics(cls, value: dict[str, float]) -> dict[str, float]:
        if len(value) > 100:
            raise ValueError("at most 100 statistic fields are accepted")
        if any(not isinstance(v, (int, float)) for v in value.values()):
            raise ValueError("statistics must be numeric")
        return value


def _watcher(obs: SportsObservation) -> dict[str, Any]:
    return {
        "agent": "LIVE_OBSERVER",
        "finding": "OBSERVATION_RECEIVED",
        "event": f"{obs.away_team} at {obs.home_team}",
        "game_status": obs.game_status,
        "game_clock": obs.game_clock,
        "period": obs.period,
        "play_description": obs.play_description,
        "observed_fields": [
            key for key, value in {
                "score": obs.home_score is not None and obs.away_score is not None,
                "game_clock": obs.game_clock is not None,
                "period": obs.period is not None,
                "play_description": obs.play_description is not None,
                "statistics": bool(obs.statistics),
            }.items() if value
        ],
    }


def _analyst(obs: SportsObservation) -> dict[str, Any]:
    result: dict[str, Any] = {
        "agent": "MATHEMATICAL_ANALYST",
        "method": "deterministic_calculations_from_supplied_observation",
        "prediction": None,
        "calculations": {},
    }
    if obs.home_score is not None and obs.away_score is not None:
        result["calculations"]["score_differential_home_minus_away"] = obs.home_score - obs.away_score
        result["calculations"]["total_score"] = obs.home_score + obs.away_score
    result["calculations"]["supplied_statistics"] = obs.statistics
    return result


def _verifier(obs: SportsObservation, retrieved_at: datetime) -> dict[str, Any]:
    observed = _parse_time(obs.observed_at)
    age_seconds = max(0.0, (retrieved_at - observed).total_seconds())
    parsed_url = urlparse(obs.source_url)
    checks = {
        "timestamp_has_timezone": True,
        "source_url_is_https": parsed_url.scheme == "https",
        "source_host_present": bool(parsed_url.netloc),
        "score_pair_complete": (obs.home_score is None) == (obs.away_score is None),
        "observation_not_future_dated": observed <= retrieved_at,
        "observation_fresh_under_120_seconds": age_seconds <= 120,
    }
    passed = all(checks.values())
    live = passed and obs.game_status in {"in_progress", "halftime"} and age_seconds <= 120
    return {
        "agent": "INDEPENDENT_VERIFIER",
        "checks": checks,
        "passed": passed,
        "observation_age_seconds": round(age_seconds, 2),
        "is_live": live,
        "confidence": "SOURCE_VALIDATED_FRESH" if live else "UNVERIFIED_OR_STALE",
        "limitations": [
            "HTTPS and freshness checks do not prove that a source is authoritative.",
            "Video content has not been visually analyzed by this API foundation.",
        ],
    }


@router.get("/agents/status")
def sports_agents_status() -> dict[str, Any]:
    return {
        "status": "FOUNDATION_READY",
        "agents": [
            {"id": "LIVE_OBSERVER", "role": "extract and summarize supplied live observations", "enabled": True},
            {"id": "MATHEMATICAL_ANALYST", "role": "reproducible calculations from supplied statistics", "enabled": True},
            {"id": "INDEPENDENT_VERIFIER", "role": "provenance, consistency, and freshness checks", "enabled": True},
        ],
        "connected_live_sources": [],
        "video_ingestion": "NOT_CONNECTED",
        "persistence": "IN_MEMORY_TEMPORARY",
        "note": "Agents are API foundations; no external sports feed or video stream is connected yet.",
    }


@router.post("/observations")
def ingest_observation(observation: SportsObservation) -> dict[str, Any]:
    retrieved = _now()
    verifier = _verifier(observation, retrieved)
    if not verifier["checks"]["source_url_is_https"] or not verifier["checks"]["score_pair_complete"]:
        raise HTTPException(status_code=422, detail={"message": "Observation failed validation", "verification": verifier})
    report = {
        "report_id": f"{observation.event_id}:{retrieved.isoformat()}",
        "event_id": observation.event_id,
        "sport": observation.sport,
        "league": observation.league,
        "source": {
            "name": observation.source_name,
            "url": observation.source_url,
            "type": observation.source_type,
        },
        "observed_at": observation.observed_at,
        "retrieved_at": retrieved.isoformat(),
        "watcher": _watcher(observation),
        "analyst": _analyst(observation),
        "verifier": verifier,
        "is_live": verifier["is_live"],
        "report_status": "VERIFIED_FRESH_OBSERVATION" if verifier["is_live"] else "RECEIVED_NOT_VERIFIED_LIVE",
    }
    _REPORTS.appendleft(report)
    return report


@router.get("/reports/latest")
def latest_reports(limit: int = 20) -> dict[str, Any]:
    if limit < 1 or limit > 100:
        raise HTTPException(status_code=422, detail="limit must be between 1 and 100")
    return {
        "reports": list(_REPORTS)[:limit],
        "count": min(len(_REPORTS), limit),
        "persistence": "IN_MEMORY_TEMPORARY",
    }
