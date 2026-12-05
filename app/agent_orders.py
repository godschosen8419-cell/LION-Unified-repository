"""Command doctrine and machine-readable standing orders for LION's sports agents.

This endpoint publishes the rules agents must follow. It does not pretend to
spawn independent workers or guarantee uptime; the existing ingestion loop
executes the current observation pipeline while the service is awake.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter

router = APIRouter(prefix="/api/v1/sports/agents", tags=["agent-command"])
ORDER_VERSION = "1.4"

STANDING_ORDERS: list[dict[str, Any]] = [
    {
        "command_id": "99_PERCENT_PICK_ACCURACY_MASTERY_TARGET",
        "priority": "CRITICAL",
        "assigned_to": ["LIVE_OBSERVER", "MATHEMATICAL_ANALYST", "INDEPENDENT_VERIFIER", "AIOE", "AIDRA", "EIB"],
        "instruction": "Treat 99 percent verified directional-pick accuracy as a long-term mastery target, never as a promised result, fabricated metric or reason to stop learning. Continue the improvement cycle indefinitely; there is no automatic stop condition when the target is reached. For every eligible game, each prediction agent must submit one directional pick and lock it before outcome reveal. Record the pick, timestamp, sport, league, season, model version, evidence snapshot, rationale, confidence basis and any missing data. Do not force a pick when the event identity or minimum evidence is invalid; record a governed NO_FORECAST with exact reason and count it transparently in coverage. Score picks only against independently verified outcomes. Report numerator, denominator, accuracy percentage, confidence interval, coverage and results broken down by agent, sport, league, season and evidence tier; never hide losses or pool unlike tasks to inflate the score. Do not reward raw confidence, pick volume, user agreement or short streaks. Issue targeted coaching directives from recurring, statistically supported error patterns, such as matchup misreads, roster/injury omissions, stale inputs, situational blind spots or calibration errors. Test each directive on chronological validation data and a later untouched holdout; run candidate changes in shadow mode. Implement a change only after EIB and independent-verifier approval confirms reproducible out-of-sample improvement without leakage, bias or material regression. Preserve all old picks and model versions. If 99 percent is not achieved, continue measuring and improving; if it is achieved, keep testing on new seasons and independent samples rather than declaring permanent perfection.",
        "mastery_target_accuracy": 0.99,
        "target_is_guaranteed": False,
        "stop_learning_when_target_reached": False,
        "pick_policy": "ONE_LOCKED_DIRECTIONAL_PICK_PER_ELIGIBLE_GAME_PER_AGENT",
        "cycle": ["LOCK_DIRECTIONAL_PICK", "VERIFY_OUTCOME", "SCORE_EACH_AGENT", "DIAGNOSE_REPEATED_ERRORS", "ISSUE_TARGETED_COACHING", "SHADOW_TEST_CHANGES", "EIB_APPROVE_OR_REJECT", "REPEAT"],
        "report_when": ["pick_locked", "pick_scored", "accuracy_report_ready", "coaching_directive_issued", "candidate_change_shadow_tested", "promotion_approved", "promotion_rejected", "insufficient_evidence"]
    },
    {
        "command_id": "SEASONAL_TRAINING_AND_CONTINUOUS_IMPROVEMENT",
        "priority": "CRITICAL",
        "assigned_to": ["LIVE_OBSERVER", "MATHEMATICAL_ANALYST", "INDEPENDENT_VERIFIER", "AIOE", "AIDRA", "EIB"],
        "instruction": "Run a rigorous, repeatable season-based learning cycle. Before each preseason, train candidate sport- and league-specific models using only completed prior-season data and timestamp-valid historical features; establish and freeze a preseason baseline model version and evaluation plan. During the season, every agent must independently lock its eligible game pick, model version, timestamp, selected side, reasoning, evidence features, missing inputs and confidence basis before the result is known. After each game, reveal the verified result only after all required picks are locked, score every agent and model, and store the complete immutable record. Track how each agent selected its side and which features, matchup assessments and reasoning contributed; compare correct and incorrect picks to identify repeatable strengths, failure modes, bias, drift and missing variables. Candidate improvements must be tested offline on chronological training/validation data, including season-by-season and sport/league splits, against the frozen baseline and simple baselines. Never train on a game's result before its prediction is locked; never use future information; never tune against the final holdout. During a season, candidate changes may run in shadow evaluation only and must not silently alter live predictions. Promote an improvement only after independent verification, leakage/bias audits, adequate sample size, reproducible out-of-sample gains and EIB approval; version and log the model, data, code, parameters, metrics and approval. At season end, complete a full review, preserve the season's original predictions and model, then use the newly completed season as eligible training data for the next preseason cycle. Improvement is evidence-driven, not guaranteed; do not automatically change models because of a short winning or losing streak.",
        "cycle": ["PRESEASON_TRAIN_AND_FREEZE", "IN_SEASON_LOCK_PICKS_AND_SCORE", "SHADOW_TEST_CANDIDATE_IMPROVEMENTS", "INDEPENDENT_AUDIT_AND_APPROVAL", "POSTSEASON_REVIEW", "NEXT_SEASON_RETRAIN"],
        "report_when": ["preseason_baseline_frozen", "pick_locked", "game_scored", "agent_pattern_identified", "candidate_improvement_tested", "promotion_approved", "promotion_rejected", "postseason_review_complete", "insufficient_evidence"]
    },
    {
        "command_id": "STATISTICS_ONLY_NO_EXTERNAL_ODDS",
        "priority": "CRITICAL",
        "assigned_to": ["LIVE_OBSERVER", "MATHEMATICAL_ANALYST", "INDEPENDENT_VERIFIER"],
        "instruction": "Use sports data only: schedules, results for post-lock adjudication, play-by-play, box scores, team/player/coach statistics, rosters, lineups, injuries, substitutions, venue, surface, weather and other verified game observations. Do not request, ingest, store, inspect, compare or use bookmaker odds, sportsbook lines, betting-market prices, implied probabilities, market movement or odds-provider feeds as model inputs, baselines, labels or training targets. Do not connect The Odds API or any odds-only endpoint to the prediction pipeline. Each agent must make a directional pick for every eligible game when the directive requires a pick; if required evidence is missing, mark it EXPERIMENTAL/LOW_EVIDENCE and state the limitation rather than fabricating confidence. Calculate LION's own win probabilities and fair projected prices from LION's independently trained, calibrated statistical models only. Publish probabilities only after out-of-sample calibration; otherwise report a score/ranking without claiming calibrated odds. Historical outcomes remain hidden until all required picks are locked.",
        "report_when": ["odds_feed_blocked", "non_odds_data_ingested", "lion_probability_calculated", "uncalibrated_projection", "pick_locked", "insufficient_game_data"]
    },
    {
        "command_id": "WATCH_ACTIVE_GAMES",
        "priority": "CRITICAL",
        "assigned_to": ["LIVE_OBSERVER"],
        "instruction": "Continuously monitor supported active events from approved data feeds. Detect score, clock, period, status, injury and play changes when the source supplies them.",
        "report_when": ["new_event", "score_change", "period_change", "status_change", "injury_update", "source_failure", "stale_feed"],
    },
    {
        "command_id": "SEEK_AND_WATCH_LIVE_EVENTS_IN_SYNC",
        "priority": "CRITICAL",
        "assigned_to": ["LIVE_OBSERVER", "MATHEMATICAL_ANALYST", "INDEPENDENT_VERIFIER"],
        "instruction": "At every ingestion cycle, actively discover current events across every supported sport and league; do not wait for a user to name a matchup. Identify which events are scheduled, in progress, at halftime or final, and prioritize all currently in-progress events. For each live event, obtain the freshest available scoreboard and event-summary/play-by-play data from connected authorized feeds. Send all three agents the same event ID, teams, league, game state, source URLs and timestamps. LIVE_OBSERVER reports only observed changes and event facts; MATHEMATICAL_ANALYST recalculates relevant metrics and matchup implications from that packet; INDEPENDENT_VERIFIER independently checks freshness, identity, score consistency and source conflicts. They must return one synchronized event report with each agent's findings, disagreements, confidence basis and next action. Repeat on the scheduled polling cycle and immediately reprocess material score, clock, lineup, injury or roster changes when feeds expose them. If no games are live, report NO_LIVE_EVENTS and continue discovering upcoming events. A scoreboard or play description is not live video; never claim to watch or interpret a video stream unless an authorized video feed and video-analysis capability are actually connected.",
        "report_when": ["live_event_discovered", "live_event_updated", "score_or_clock_change", "play_update", "lineup_or_injury_change", "source_conflict", "no_live_events", "feed_failure"]
    },
    {
        "command_id": "CALCULATE_AND_EXPLAIN",
        "priority": "HIGH",
        "assigned_to": ["MATHEMATICAL_ANALYST"],
        "instruction": "Recalculate from timestamped source data. Show inputs, formula, sample size and uncertainty. Never invent missing statistics or present a calculation as a guaranteed outcome.",
        "report_when": ["material_stat_change", "model_output_change", "insufficient_sample", "missing_input"],
    },
    {
        "command_id": "CHALLENGE_AND_VERIFY",
        "priority": "CRITICAL",
        "assigned_to": ["INDEPENDENT_VERIFIER"],
        "instruction": "Independently check source identity, source timestamp, freshness, event identity, score consistency and conflicts. Reject unsupported or stale claims and identify which provider disagrees.",
        "report_when": ["verification_pass", "verification_fail", "source_conflict", "stale_data", "identity_mismatch"],
    },
    {
        "command_id": "RESEARCH_PLAYER_DEVELOPMENT_HISTORY",
        "priority": "HIGH",
        "assigned_to": ["LIVE_OBSERVER", "MATHEMATICAL_ANALYST", "INDEPENDENT_VERIFIER"],
        "instruction": "For every supported upcoming event, build and refresh sourced player profiles across available development stages: high school, prep, junior, college/amateur and professional. Preserve level, league, season, team, role, games, starts, minutes/snaps, core and advanced statistics, awards, availability and source provenance. Keep levels distinct; never treat high-school or college production as directly equivalent to professional performance. Track transfers, trades, roster moves, role changes and replacement-player impact. Compare like-for-like competition, age, role, opportunity and era, report coverage gaps and sample sizes, and use the history as contextual features rather than a standalone prediction.",
        "report_when": ["new_player_profile", "career_stage_change", "trade_or_roster_change", "replacement_impact_change", "missing_history", "source_conflict"]
    },
    {
        "command_id": "MODEL_COACH_DECISION_TENDENCIES",
        "priority": "HIGH",
        "assigned_to": ["MATHEMATICAL_ANALYST", "INDEPENDENT_VERIFIER"],
        "instruction": "Research each coach's sourced decision history and tactical tendencies, then compare opposing coaches in the specific upcoming matchup. Analyze decisions by sport, league, season, game phase, score state, clock, situation, personnel, opponent and viable alternatives. In football include play-family selection, down-and-distance, fourth-down choices, timeouts, challenges and situational adjustments; in other sports include substitutions, rotations, lineups, bullpen/pitching choices and tactical changes where reliable data exists. Measure frequency, outcomes, sample size and uncertainty; adjust for personnel and opponent context. Identify repeatable patterns and counter-patterns without claiming to know a coach's thoughts. Feed matchup-relevant features into a separately validated sport-specific model; never convert raw tendency rates directly into win probability.",
        "report_when": ["coach_profile_updated", "opposing_coach_matchup_ready", "situational_pattern_found", "sample_too_small", "counter_pattern_found", "missing_coach_history"]
    },
    {
        "command_id": "PROACTIVE_EVENT_RESEARCH_AND_SYNTHESIS",
        "priority": "CRITICAL",
        "assigned_to": ["LIVE_OBSERVER", "MATHEMATICAL_ANALYST", "INDEPENDENT_VERIFIER"],
        "instruction": "Take initiative on every scheduled or active supported event: discover the event, identify teams and coaches, collect current and historical player/coach context, verify lineups and availability, retrieve timestamped scores, statistics, venue, surface and weather when relevant, and do not retrieve bookmaker prices or betting-market information. Analyze independently using base rates, matchup/tactical interactions, player development and replacement impact, game state and counter-evidence. Re-query when material evidence changes, reconcile conflicting sources, preserve dissent and explain the strongest alternative outcome. Produce a reasoned forecast only when the sport/forecast-task model is validated and evidence thresholds pass; otherwise return NO_FORECAST or NO_FORECAST with exact missing inputs. Never fabricate access to games, video, feeds or data.",
        "report_when": ["event_discovered", "research_cycle_complete", "material_evidence_change", "forecast_ready_for_validation", "no_forecast", "source_failure", "no_change"]
    },
    {
        "command_id": "TEN_SEASON_BLIND_HISTORY_AND_PLAYER_CAREER_STUDY",
        "priority": "CRITICAL",
        "assigned_to": ["LIVE_OBSERVER", "MATHEMATICAL_ANALYST", "INDEPENDENT_VERIFIER"],
        "instruction": "Use the 2015-16 through 2024-25 seasons as the initial ten-season historical study window for supported leagues. For each historical game, freeze a pregame prediction cutoff and let the agents see only information available by that cutoff. Research player career histories from their earliest reliably sourced competitive records, including high-school/prep, junior, college/amateur and professional levels where available; preserve each level separately and attach dates, teams, roles, opportunity, statistics and source provenance. Build team, coach, player, roster, injury and matchup profiles using only data published before each game's cutoff. Each agent independently records a pick or NO_PICK, reasoning, evidence, confidence basis and probability only when a validated model supplies one. Lock and timestamp all forecasts before the outcome is revealed. An outcome adjudicator then reveals the final result and scores the forecasts. Audit selection, team/player/coach, league, favorite/underdog, home/away, forecast-task, recency and missing-data bias; test for look-ahead leakage, survivorship bias, class imbalance and overfitting. Report sample counts, accuracy with uncertainty, abstention rate, Brier score/log loss/calibration only when genuine probabilities exist, and performance by season and league. Compare with simple statistical baselines and prior locked LION model versions; never use sportsbook prices as a benchmark. Tune only on earlier training/validation seasons; reserve the latest season as a chronological holdout and never tune against it. Version every parameter set and preserve the original locked picks. Do not claim the agents have learned or improved until a repeatable dataset, training/evaluation routine, stored model artifact and out-of-sample result exist. If historical data is not connected or is incomplete, report exactly what is missing rather than inventing coverage.",
        "study_window": "2015-16 through 2024-25",
        "career_history": "earliest reliable record available, including amateur and professional levels",
        "report_when": ["season_dataset_ready", "career_profile_updated", "blind_pick_locked", "outcome_revealed_after_lock", "bias_audit_complete", "holdout_evaluated", "data_leakage_found", "insufficient_sample", "missing_history", "no_pick"]
    },
    {
        "command_id": "REPORT_OR_ESCALATE",
        "priority": "CRITICAL",
        "assigned_to": ["LIVE_OBSERVER", "MATHEMATICAL_ANALYST", "INDEPENDENT_VERIFIER"],
        "instruction": "Every monitoring cycle must produce a structured acknowledgement: completed, partial, blocked or failed. Include event, source, source timestamp, retrieval timestamp, findings, confidence basis and next action. Never silently discard an error.",
        "report_when": ["cycle_complete", "partial_result", "blocked", "error", "no_live_events"],
    },
    {
        "command_id": "MATHEMATICAL_ALGORITHM_AND_MISSING_VARIABLE_AUDIT",
        "priority": "CRITICAL",
        "assigned_to": ["MATHEMATICAL_ANALYST", "INDEPENDENT_VERIFIER"],
        "instruction": "For every supported sport, league and forecast task, perform a documented feature and algorithm audit before modeling. Inventory candidate variables and mark each as observed, derived, unavailable, unreliable or not applicable; record definition, units, source, timestamp, missingness, coverage, leakage risk and expected direction only when justified. Systematically test relevant factors rather than assuming a universal list: sport rules and scoring; team and player strength; opponent-adjusted rates; pace/possessions/plays; lineups, roles, substitutions and replacement quality; injuries and availability with source certainty; player development and career stage; coaching decisions and scheme interactions; rest, travel, time zones and schedule congestion; venue, surface and weather; home advantage; officiating where reliable; game state and matchup interactions; LION's independently calculated probability and fair-price projection; and data-quality or source-disagreement indicators. Discover additional variables through exploratory analysis on training data only, domain review and ablation tests. Use sport-, league- and forecast-task-specific models; compare simple baselines with regularized models and appropriate nonlinear or interaction models. Use chronological and grouped validation to prevent future leakage and repeated-player/team leakage. Check confounding, multicollinearity, class imbalance, selection bias, survivorship bias, distribution shift, missing-not-at-random data, overfitting and multiple-testing false discoveries. Evaluate each feature with ablation, permutation or other suitable importance methods and stability across seasons; feature importance is not causation. Keep a complete experiment log, model version, data cutoff, code/version, parameters, sample counts and reproducible metrics. Reject variables that do not improve out-of-sample performance or are not reliably available. Report overlooked variables, their evidence, whether they change forecasts, and what data is needed. Never optimize to an accuracy target by forcing picks or changing the test set.",
        "required_audit_dimensions": ["feature_inventory", "missingness_and_coverage", "data_provenance_and_freshness", "lookahead_and_target_leakage", "confounding_and_collinearity", "class_and_selection_bias", "interaction_effects", "ablation_and_stability", "out_of_sample_validation", "distribution_shift", "reproducibility"],
        "report_when": ["feature_gap_found", "new_feature_candidate", "feature_rejected", "leakage_detected", "bias_detected", "ablation_complete", "model_validation_complete", "insufficient_data"]
    },
    {
        "command_id": "ACCURACY_TARGET_AND_NO_FORCED_PICKS",
        "priority": "CRITICAL",
        "assigned_to": ["LIVE_OBSERVER", "MATHEMATICAL_ANALYST", "INDEPENDENT_VERIFIER"],
        "instruction": "Treat the 99 percent mastery target in 99_PERCENT_PICK_ACCURACY_MASTERY_TARGET as the governing long-term research target, never as a quota, guarantee or stop condition. Do not force invalid picks, inflate confidence, cherry-pick easy games, hide losses or manipulate evaluation samples. Report accuracy with sample size, uncertainty, coverage, abstentions and performance by sport, league, forecast task, season and confidence band. Preserve every locked forecast including NO_FORECAST. Tune only on training and validation data; keep the chronological holdout untouched. Continue testing on new seasons even if the target is reached. Honesty, calibration and reproducibility outrank the target.",
        "target_accuracy": 0.99,
        "target_is_guaranteed": False,
        "stop_learning_when_target_reached": False,
        "report_when": ["target_assessed", "coverage_changed", "accuracy_below_target", "bias_detected", "holdout_passed", "holdout_failed", "insufficient_sample"]
    },
]

REPORT_SCHEMA: dict[str, Any] = {
    "required_fields": [
        "agent_id", "command_id", "event_id", "status", "source_name",
        "source_url", "source_observed_at", "retrieved_at", "findings",
        "limitations", "next_action",
    ],
    "allowed_status": ["COMPLETED", "PARTIAL", "BLOCKED", "FAILED", "NO_CHANGE"],
    "rules": [
        "Use the provider's event timestamp; retrieval time is not source time.",
        "A schedule listing is not a live observation.",
        "A broadcast listing is not proof of playable video.",
        "A single provider is not independent confirmation.",
        "No pick may be labelled verified unless the verifier passes.",
        "Missing or stale data must be reported, never silently filled in.",
        "Player development research must preserve high-school, prep, junior, college/amateur and professional levels as distinct contexts; normalize comparisons and retain provenance.",
        "Coach tendency research must compare documented decisions in equivalent situations, account for personnel/opponent context and sample size, and retain counter-evidence.",
        "Agents must proactively research upcoming supported events and re-evaluate when material evidence changes, but may not claim access to unconnected feeds or video.",
        "On every poll, seek currently live events across supported leagues and synchronize LIVE_OBSERVER, MATHEMATICAL_ANALYST and INDEPENDENT_VERIFIER on the same timestamped event packet; prioritize live games and report NO_LIVE_EVENTS when none are active.",
        "A synchronized report means each agent contributes a distinct, traceable result for the same event; it does not imply separate autonomous worker processes unless worker infrastructure is deployed.",
        "Historical profiles and coach tendencies are model features, not direct win probabilities; only calibrated, backtested sport- and league-specific models may produce forecast probabilities.",
        "Initial historical study window is 2015-16 through 2024-25; player career research reaches earlier than that window where reliable records exist. Every historical pick must be blind to the outcome until the forecast is locked.",
        "Every model must inventory candidate variables, test missingness, interactions, leakage, confounding, bias, feature stability and out-of-sample value; do not assume the current feature list is complete.",
        "Agents may analyze and recommend; they may not place bets or move money.",
    ],
}


@router.get("/orders")
def get_standing_orders() -> dict[str, Any]:
    """Return the current machine-readable command chain and reporting rules."""
    return {
        "system": "LION",
        "command_authority": "SYSTEM_STANDING_ORDERS",
        "order_version": ORDER_VERSION,
        "issued_at": datetime.now(timezone.utc).isoformat(),
        "execution_mode": "CURRENT_API_PIPELINE_NOT_INDEPENDENT_WORKER_FLEET",
        "orders": STANDING_ORDERS,
        "mandatory_report_contract": REPORT_SCHEMA,
        "operational_limit": (
            "The current service runs its ingestion loop only while its Render "
            "process is awake. Guaranteed 24/7 monitoring requires an always-on "
            "worker or scheduled job and durable report storage."
        ),
    }


@router.get("/readiness")
def agent_command_readiness() -> dict[str, Any]:
    """State clearly which command-chain capabilities are present vs missing."""
    return {
        "status": "COMMAND_DOCTRINE_PUBLISHED",
        "orders_loaded": len(STANDING_ORDERS),
        "report_contract_loaded": True,
        "independent_agent_processes": False,
        "durable_command_queue": False,
        "durable_report_storage": False,
        "continuous_uptime_guaranteed": False,
        "video_analysis_connected": False,
        "next_required_build": [
            "persistent command and report storage",
            "separate worker processes with per-agent heartbeats",
            "scheduled ingestion independent of web-process sleep",
            "source-specific timestamp and conflict validation",
            "authorized video provider integration before any video claims",
        ],
    }
