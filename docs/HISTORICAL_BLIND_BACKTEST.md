# LION Historical Blind Backtest — 2015–2025

## Objective
Evaluate pre-game forecasts for NFL and NHL games over the 2015–2025 seasons without allowing the prediction process to see final scores, post-game statistics, or other outcome-derived fields. This is a chronological backtest, not a claim that an agent literally watched every broadcast.

## Data sources and coverage
- NFL: nflverse publishes play-by-play data from 1999 onward, plus schedules, player weekly statistics, rosters, depth charts, and weekly injury reports. Use the public nflverse releases and respect their published license/attribution terms. Documentation: https://github.com/nflverse/nflfastR and https://nflreadpy.nflverse.com/api/load_functions/
- NHL: Sportradar documents historical NHL API coverage back to the 2013 season and notes that official NHL data has been used since 2015. Historical schedules provide game IDs; game summary, boxscore, analytics, and play-by-play feeds are retrieved by game ID. This requires authorized Sportradar credentials and plan entitlements. Documentation: https://developer.sportradar.com/ice-hockey/docs/nhl-ig-historical-data
- Current BERGAN ESPN scoreboard ingestion is useful for schedule discovery, but scoreboard metadata alone is not a historical player/lineup/odds training dataset.

## Leakage-proof protocol
1. Define the target seasons as 2015 through 2025 inclusive (11 season labels; ten elapsed years between 2015 and 2025).
2. Normalize game IDs, teams, players, kickoff/puck-drop times, venues, and season/week identifiers.
3. Build a strict pre-game feature snapshot for each event. Every feature must have a source timestamp no later than the forecast cutoff. Exclude final scores, post-game box scores, game-derived player stats, and any field populated after kickoff.
4. Split chronologically: train on earlier seasons, tune on a later validation block, and reserve the newest seasons as an untouched test block. Do not randomly mix games across time.
5. At each game, generate and persist the prediction before revealing the final result to the evaluator. Update rolling team/player form only after the previous game has completed.
6. Compare the frozen prediction with the result in a separate evaluator process. Record model version, feature cutoff, source lineage, probability, market, odds timestamp, and outcome.
7. Report calibration (Brier score, log loss, reliability bins), accuracy, closing-line value where reliable odds exist, ROI after vig, drawdown, and sample size. Report results by season, league, market, and confidence bucket.
8. Benchmark against simple baselines (home-field advantage, Elo, and market-implied probability where timestamped odds exist). A complex agent is not accepted unless it beats baselines out of sample.

## Agent responsibilities
- Data curator: acquire and normalize historical schedules, rosters, player stats, injuries, and odds.
- Pre-game analyst: create only timestamp-valid features and issue a probability distribution before the event.
- Independent leakage auditor: reject any feature whose timestamp is after the prediction cutoff or whose origin contains game outcome information.
- Evaluator: reveal outcomes only after prediction records are frozen; score and calibrate the model.
- Risk reviewer: translate a validated probability edge and current price into a stake range only after the model passes calibration checks.

## Important limitations
- Historical NFL play-by-play and box scores describe what happened during games. They are useful for labels and retrospective analysis, but they must never be fed into that same game's pre-game feature set.
- NHL historical access requires a licensed provider key and plan access. Do not put provider keys in Android code or GitHub; store them as backend environment secrets.
- Public scoreboard feeds do not provide complete historical starting lineups, injury snapshots, or timestamped sportsbook odds. Those must be sourced separately before the system can make defensible player/lineup or betting-market probability claims.
- Watching full video is not required for the initial statistical backtest and cannot be claimed from scoreboard or play-by-play rows. Video analysis would require separately licensed recordings and a video-processing pipeline.

## Acceptance gate
No win percentage, recommended wager size, or “trained” status is shown in the app until the model has passed chronological holdout evaluation, calibration reporting, source-timestamp audit, and a reproducible test run. Parlays are priced from verified leg probabilities and correlation assumptions; multiplying independent probabilities without validating independence is not acceptable.
