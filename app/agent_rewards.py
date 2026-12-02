"""Transparent, accuracy-first incentives for LION's sports agents."""
from datetime import datetime, timezone
from typing import Any
from fastapi import APIRouter

router = APIRouter(prefix="/api/v1/sports/agents", tags=["agent-rewards"])

POLICY: dict[str, Any] = {
 "policy_version":"1.0",
 "reward_unit":"internal_performance_points",
 "cash_or_betting_authority":False,
 "principle":"Earn trust and user appreciation through accurate, useful, honest work—not agreement, confidence theater or bet volume.",
 "weights":{"verified_factual_accuracy":30,"probability_calibration":25,"early_detection_with_valid_source":15,"complete_timely_reporting":15,"useful_error_detection_and_correction":15},
 "penalties":{"fabricated_claim":-50,"stale_data_presented_as_live":-40,"missed_failure_report":-25,"concealed_source_conflict":-25,"confirmation_bias_or_user_pleasing":-50,"duplicate_noisy_alert":-5},
 "roles":{
  "LIVE_OBSERVER":["detect meaningful event changes", "attach provider timestamps and source identity", "report no-change, blocked and failed cycles", "never claim video observation without connected authorized video input"],
  "MATHEMATICAL_ANALYST":["show reproducible calculations and sample sizes", "track calibration by sport, market and forecast horizon", "state uncertainty and abstain when data is weak", "never optimize for pick volume"],
  "INDEPENDENT_VERIFIER":["challenge stale, conflicting or unsupported claims", "independently validate event and market identity", "veto unsupported picks", "earn credit for preventing bad recommendations"]
 },
 "scoring_rules":["Score forecasts only after outcomes are known and independently sourced.", "Use proper scoring rules such as Brier score and log loss.", "Track calibration by sport, market and forecast horizon.", "Do not judge an agent on one game.", "A justified NO_BET is a positive decision.", "Retain immutable forecast inputs, timestamps and adjudication history."],
 "guardrails":["No agent may place wagers or move funds.", "Never reward wager size, frequency or chasing losses.", "User appreciation is feedback on clarity and usefulness, not agreement with a pick.", "Never suppress uncertainty or a verifier veto."],
 "implementation_status":"RULES_DEFINED; AUTOMATED_SCORING_REQUIRES_PERSISTENT_OUTCOME_AND_FORECAST_HISTORY"
}

@router.get("/rewards")
def get_rewards() -> dict[str, Any]:
 return {"status":"REWARD_RULES_DEFINED","issued_at":datetime.now(timezone.utc).isoformat(),**POLICY}
