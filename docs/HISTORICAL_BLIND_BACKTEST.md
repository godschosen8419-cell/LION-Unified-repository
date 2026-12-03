# LION NFL Historical Blind Backtest — 2010–2025

## Objective and scope

Score every available NFL regular-season and postseason game from the 2010 through 2025 seasons. Each forecast must be frozen before kickoff. The prediction process must not receive that game's final score, post-game box score, or any other outcome-derived field. The evaluator may join the outcome only after the forecast is immutable.

This is a statistical historical replay, not a claim that an agent literally watched every original broadcast. Historical play-by-play is used to learn prior team/player tendencies and to explain completed games; it is never used as a same-game pre-kickoff feature.

## Data sources and coverage

- NFL schedules, game IDs, kickoff times, venue, final scores and available market fields: nflverse schedule data.
- NFL play-by-play: nflverse releases, for play tendencies and historical labels/context.
- Weekly player and team statistics: nflverse data, with each row assigned to its actual game/week and made available only after that game has completed.
- Rosters, depth charts and injuries: use only archived records with a verifiable publication/observation timestamp. If a historical season lacks a reliable pre-kickoff snapshot, mark the feature unavailable; never backfill it from a later roster or injury report.
- Sportsbook odds: use only historical snapshots with a timestamp and named bookmaker/market. Closing lines may be evaluated as a separate decision-time scenario only when the model cutoff is explicitly set to that timestamp. Do not pretend a closing line was available earlier in the week.

Primary public data documentation: https://github.com/nflverse/nflverse-data and https://nflreadpy.nflverse.com/api/load_functions/

## Blind, chronological protocol

1. Scored window: all available NFL games in seasons 2010–2025 inclusive. Report exact season, game and market coverage; identify missing records rather than silently dropping them.
2. Optional warm-up: 2009 history may initialize team strength and rolling form for the first 2010 forecast, but 2009 games are not included in the scored sample.
3. Establish one canonical game ID, team IDs, home/away designation, scheduled kickoff in UTC, venue and season/week for every game.
4. For each game, construct a pre-kickoff feature snapshot. A feature is admissible only when its source observation timestamp is at or before the declared forecast cutoff. Previous-game statistics become available only after the previous game is final.
5. Use strictly chronological, walk-forward training. At each test date, fit only on earlier seasons/games. Never randomly split games across time. Keep the final untouched holdout separate from feature/model selection.
6. Freeze the prediction record before joining the target outcome. Store game ID, model/version, feature cutoff, source lineage, missingness, probability, market/price snapshot and creation timestamp. Reject duplicate writes and edits to frozen predictions.
7. A separate evaluator joins final results after the forecast is frozen. The predictor process must not receive the final score or target label for that game.
8. Repeat for each available game. Publish coverage counts and a per-game audit trail so the system cannot quietly select only favorable examples.

## Feature groups to evaluate

- Team form: prior-game rolling points for/against, point differential, win rate, offensive/defensive efficiency where available, home/away splits and opponent-adjusted strength.
- Play style: prior-game play-call rates and success by down/distance, situation, formation/personnel and opponent scheme. Use only play-by-play from games completed before kickoff.
- Player availability and usage: only timestamped pregame roster, depth-chart, injury and workload observations. Explicitly report years where this evidence is incomplete.
- Context: rest days, travel, venue, roof/surface and weather forecast/observation available by the cutoff.
- Market: moneyline, spread and total only with bookmaker, market, odds, and timestamp. Keep market-aware and market-blind model tracks separate.

## Required markets and metrics

Evaluate these independently; do not collapse them into one headline percentage:

- Moneyline / game winner: accuracy, log loss, Brier score, calibration by probability band, and comparison with home-team and market-implied baselines.
- Spread: ATS accuracy, predicted margin error, line/price timestamp, and closing-line value only where comparable snapshots exist.
- Total: over/under accuracy, predicted total error, line/price timestamp, and calibration.
- Betting simulation: report vig-adjusted ROI, drawdown, stake sizing assumptions and uncertainty only after valid odds and calibrated probabilities are available. Do not treat raw accuracy as profitability.

Report sample size, missing-data coverage, confidence intervals, reliability tables, performance by season and market, and results against simple baselines. A more complex model is not accepted unless it improves out-of-sample metrics without worsening calibration or concealing risk.

## Leakage and integrity tests

- Reject any feature timestamp later than the forecast cutoff.
- Reject final scores, game-derived player statistics, post-game injuries/rosters, and target-derived fields from same-game predictor inputs.
- Assert each rolling feature is computed from strictly earlier games for that team.
- Assert train timestamps precede validation/test timestamps.
- Assert predictions are persisted before evaluator outcome joins and are immutable.
- Add deliberately corrupted fixtures (future timestamp, final score in features, shuffled chronology, duplicate game ID) and require the pipeline to fail closed.
- Verify source row counts, duplicate IDs, team mapping, timezone conversion, missingness and season coverage.
- Run deterministic repeatability tests and preserve the dataset/version hashes and model configuration with every report.

## Agent responsibilities

- Data curator: acquire, normalize and version source data with provenance and timestamp semantics.
- Pre-game analyst: construct cutoff-valid features and issue a probability distribution before kickoff.
- Independent leakage auditor: inspect feature lineage and chronological boundaries; reject contaminated snapshots.
- Evaluator: reveal outcomes only after predictions are frozen; score all eligible games.
- AIOE: recommend feature/data-quality improvements based on out-of-sample diagnostics; never silently tune on the holdout.
- AIDRA: report failures and repair proposals; code changes require tests and review.
- EIB: block any pick/claim when source coverage, calibration, or leakage checks fail.
- SHI-LANG: carry versioned, traceable messages with game ID, cutoff, source timestamps and model version.

## Current implementation boundary

The current BERGAN repository contains live schedule/odds adapters, descriptive football play analysis, sports-agent observation APIs and a unified orchestration skeleton. Those pieces are not, by themselves, a historical training/backtest engine. The documented 2015–2025 plan was incomplete for the requested 2010–2025 window. Do not display a “trained,” “backtested,” or “verified edge” status until the historical data loader, blind predictor, separate evaluator, leakage tests and reproducible report have actually run successfully.

## Acceptance gate

No recommendation or betting stake is authorized until all eligible 2010–2025 games have been accounted for, the blind walk-forward run is reproducible, the leakage suite passes, the model beats stated baselines out of sample, and probability calibration and vig-adjusted market results are reported honestly. Missing historical injury, lineup or odds snapshots must remain explicitly missing—not invented.
