"""Independent market-movement intelligence for LION.

Market observations are optional external benchmarks, never the source of LION's
own sports forecast. Odds/prices are optional fields and are not required for
movement analysis. The module evaluates timestamped line/market-value changes,
source disagreement, movement speed and optional comparison to LION estimates.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from statistics import median
from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator

router = APIRouter(prefix="/api/v1/market-intelligence", tags=["market-movement-intelligence"])


def _parse_timestamp(value: str) -> datetime:
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("observed_at must include a timezone")
    return stamp.astimezone(timezone.utc)


class MarketObservation(BaseModel):
    source_name: str = Field(min_length=2, max_length=120)
    source_url: str = Field(min_length=8, max_length=1000)
    observed_at: str
    market_type: str = Field(min_length=2, max_length=120)
    selection: str = Field(min_length=1, max_length=160)
    value: float
    unit: Literal["spread_points", "total_points", "prop_line", "price_decimal", "implied_probability", "index"]
    # Optional benchmark fields. LION's own forecast does not depend on them.
    reference_probability: float | None = Field(default=None, gt=0, lt=1)

    @field_validator("observed_at")
    @classmethod
    def validate_timestamp(cls, value: str) -> str:
        _parse_timestamp(value)
        return value

    @field_validator("source_url")
    @classmethod
    def validate_source_url(cls, value: str) -> str:
        if not value.startswith("https://"):
            raise ValueError("source_url must use HTTPS")
        return value


class MarketMovementRequest(BaseModel):
    sport: str = Field(min_length=2, max_length=60)
    event_id: str = Field(min_length=1, max_length=160)
    observations: list[MarketObservation] = Field(min_length=1, max_length=1000)
    lion_probability: float | None = Field(default=None, gt=0, lt=1)
    lion_model_version: str | None = Field(default=None, max_length=80)


@router.get("/policy")
def market_intelligence_policy() -> dict[str, Any]:
    return {
        "system": "LION Unified",
        "primary_intelligence": "Independent sports data, statistical models, tactical analysis, player/team performance and verified game context.",
        "market_role": "Optional external benchmark and movement signal; never the source of LION's own prediction.",
        "odds_required": False,
        "odds_usage": "Optional mathematical comparison only when supplied; no odds provider credential is required.",
        "tracked_signals": [
            "spread and handicap movement",
            "totals movement",
            "player-prop line movement",
            "price/implied-probability movement when voluntarily supplied",
            "movement velocity and source disagreement",
            "divergence between LION's independent estimate and external market consensus",
        ],
        "guardrails": [
            "Movement is not proof of informed action or predictive value.",
            "Source, timestamp, market identity and unit must be preserved.",
            "Never infer a probability from a spread/total without a separately validated conversion model.",
            "Market data cannot overwrite LION's independent forecast.",
        ],
    }


@router.post("/analyze")
def analyze_market_movement(payload: MarketMovementRequest) -> dict[str, Any]:
    grouped: dict[tuple[str, str, str, str], list[MarketObservation]] = defaultdict(list)
    for item in payload.observations:
        grouped[(item.market_type, item.selection, item.unit, item.source_name)].append(item)

    source_moves: list[dict[str, Any]] = []
    for (market_type, selection, unit, source), rows in grouped.items():
        ordered = sorted(rows, key=lambda row: _parse_timestamp(row.observed_at))
        first, last = ordered[0], ordered[-1]
        elapsed = (_parse_timestamp(last.observed_at) - _parse_timestamp(first.observed_at)).total_seconds()
        delta = last.value - first.value
        source_moves.append({
            "source_name": source,
            "market_type": market_type,
            "selection": selection,
            "unit": unit,
            "observations": len(ordered),
            "opening_value": first.value,
            "latest_value": last.value,
            "movement": round(delta, 6),
            "absolute_movement": round(abs(delta), 6),
            "elapsed_seconds": round(elapsed, 2),
            "movement_per_hour": round(delta / (elapsed / 3600), 6) if elapsed > 0 else None,
            "first_observed_at": first.observed_at,
            "last_observed_at": last.observed_at,
            "reference_probability_latest": last.reference_probability,
        })

    consensus: list[dict[str, Any]] = []
    consensus_groups: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for move in source_moves:
        consensus_groups[(move["market_type"], move["selection"], move["unit"])].append(move)
    for (market_type, selection, unit), moves in consensus_groups.items():
        latest_values = [item["latest_value"] for item in moves]
        deltas = [item["movement"] for item in moves]
        consensus.append({
            "market_type": market_type,
            "selection": selection,
            "unit": unit,
            "source_count": len(moves),
            "latest_median_value": median(latest_values),
            "median_movement": median(deltas),
            "source_value_range": round(max(latest_values) - min(latest_values), 6),
            "source_movements": [item["movement"] for item in moves],
            "agreement": "HIGH" if len(moves) > 1 and max(latest_values) - min(latest_values) <= 0.5 else "MIXED_OR_SINGLE_SOURCE",
        })

    # Probability comparison is only performed for explicitly supplied probability
    # benchmarks; spread/total/prop values are never converted into probabilities.
    benchmark_probabilities = [
        item.reference_probability for item in payload.observations
        if item.reference_probability is not None
    ]
    benchmark_median = median(benchmark_probabilities) if benchmark_probabilities else None
    divergence = (
        round(payload.lion_probability - benchmark_median, 6)
        if payload.lion_probability is not None and benchmark_median is not None else None
    )
    return {
        "system": "LION Unified",
        "event_id": payload.event_id,
        "sport": payload.sport,
        "analysis_timestamp": datetime.now(timezone.utc).isoformat(),
        "lion_model": {
            "probability": payload.lion_probability,
            "model_version": payload.lion_model_version,
            "derived_independently": True,
        },
        "market_benchmark": {
            "available": bool(payload.observations),
            "reference_probability_median": benchmark_median,
            "lion_minus_market_probability": divergence,
            "probability_comparison_status": (
                "COMPARISON_AVAILABLE" if divergence is not None
                else "NO_PROBABILITY_BENCHMARK_SUPPLIED"
            ),
            "odds_or_price_required": False,
        },
        "movement_analysis": {
            "source_movement_count": len(source_moves),
            "consensus_group_count": len(consensus),
            "source_movements": source_moves,
            "cross_source_consensus": consensus,
        },
        "interpretation_rules": [
            "A market move is a descriptive observation, not proof of sharp action, injury information or future outcome.",
            "Compare like-for-like event, market, selection, unit and timestamps.",
            "A single source cannot establish market-wide consensus.",
            "A market disagreement is a research trigger; LION's forecast remains independent.",
        ],
        "status": "MARKET_MOVEMENT_ANALYZED_NOT_A_PICK",
    }
