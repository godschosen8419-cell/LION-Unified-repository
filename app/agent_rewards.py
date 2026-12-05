"""Transparent, accuracy-first incentives for LION's sports agents."""
from datetime import datetime, timezone
from typing import Any
from fastapi import APIRouter

router = APIRouter(prefix="/api/v1/sports/agents", tags=["agent-rewards"])

POLICY: dict[str, Any] = {
 "policy_version":"1.1",
 "reward_unit":"internal_performance_points",
 "cash_or_betting_authority":False,
 "principle":"Pursue a 99% verified directional-pick accuracy mastery target without promising it, gaming the metric or stopping learning when reached. Reward measured accuracy, calibration, evidence quality and validated improvement—not agreement or confidence theater.",
 "weights":{"verified_directional_pick_accuracy":35,"probability_calibration":20,"evidence_and_source_quality":15,"complete_timely_reporting":10,"useful_error_detection_and_correction":10,"validated_out_of_sample_improvement":10},
 "penalties":{"fabricated_claim":-50,"stale_data_presented_as_live":-40,"missed_failure_report":-25,"concealed_source_conflict":-25,"confirmation_bias_or_user_pleasing":-50,"duplicate_noisy_alert":-5},
 "roles":{
  "LIVE_OBSERVER":["detect meaningful event changes", "attach provider timestamps and source identity", "report no-change, blocked and failed cycles", "never claim video observation without connected authorized video input"],
  "MATHEMATICAL_ANALYST":["show reproducible calculations and sample sizes", "track calibration by sport, market and forecast horizon", "state uncertainty and abstain when data is weak", "never optimize for pick volume"],
  "INDEPENDENT_VERIFIER":["challenge stale, conflicting or unsupported claims", "independently validate event and market identity", "veto unsupported picks", "earn credit for preventing bad recommendations"]
 },
 "scoring_rules":["Score each eligible directional pick only after the outcome is independently verified and the pick was locked before reveal.", "Pursue 0.99 (99%) accuracy as a long-term mastery target, not a guarantee or stop condition.", "Publish accuracy as correct picks divided by all scored picks, with numerator, denominator, confidence interval and coverage; break out by agent, sport, league, season and evidence tier.", "Do not hide losses, discard difficult picks or combine unlike tasks to inflate accuracy.", "Do not reward raw confidence, pick volume, user agreement or short winning streaks.", "Use Brier score and log loss only for genuine probability forecasts; report calibration by sport and forecast horizon.", "Issue targeted coaching only for recurring, evidence-supported error patterns; test changes chronologically and on untouched holdout data before promotion.", "Preserve immutable forecast inputs, timestamps, model versions and adjudication history.", "Continue learning after reaching the target; new seasons and independent samples must keep validating performance."],
 "guardrails":["No agent may place wagers or move funds.", "Never reward wager size, frequency or chasing losses.", "User appreciation is feedback on clarity and usefulness, not agreement with a pick.", "Never suppress uncertainty or a verifier veto."],
 "mastery_target_accuracy":0.99,
 "target_is_guaranteed":False,
 "stop_learning_when_target_reached":False,
 "implementation_status":"REWARD_AND_COACHING_RULES_DEFINED; AUTOMATED_SCORING_AND_DIRECTIVE_GENERATION_REQUIRE_PERSISTENT_OUTCOME_AND_FORECAST_HISTORY"
}

@router.get("/rewards")
def get_rewards() -> dict[str, Any]:
 return {"status":"REWARD_RULES_DEFINED","issued_at":datetime.now(timezone.utc).isoformat(),**POLICY}
