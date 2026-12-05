# LION Sports Intelligence — Product Design & Implementation Blueprint

## Purpose
Build a unified sports intelligence product using proven interaction patterns from leading analytics platforms while retaining LION's own architecture, models, and governance. This is a product specification, not a claim that every feature is already implemented or live.

Reference patterns reviewed:
- PFF Player Prop Tool: projections, consensus lines, cover probability, edge, matchup context, and recent hit rates.
- Action Network: live odds, picks feeds, alerts, personalized dashboards, and performance tracking.
- nfelo: NFL game previews, power ratings, EPA tiers, QB comparisons, model history, and calculators.
- Covers: multi-sport matchup pages, picks, consensus, odds, and editorial context.
- OddsJam / odds-screen category: market comparison, positive-EV screening, arbitrage scanning, and line movement.
- Rithmm: user-configurable model-building and model comparison.

Do not copy competitor branding, text, proprietary models, or visual assets. Use these patterns as product research only.

## Product positioning
LION is an intelligence-first sports prediction and analysis platform, not a sportsbook. It estimates outcomes, explains its evidence, compares estimates with market prices, and records every forecast for audit. No automatic wagering, wallet, or bet placement is in scope.

## Information architecture
1. **Command Center** — today's/upcoming games, sport and league filters, high-priority alerts, model status, and strongest model disagreements.
2. **Game Center** — one complete matchup workspace.
3. **Player Lab** — player projections, usage, matchup, availability, recent performance, and prop-market comparison.
4. **Prediction Board** — ranked model forecasts across moneyline, spread, total, player props, and other supported markets.
5. **Market Intelligence** — odds comparison, opening/current/closing line movement, implied probability, no-vig consensus, and market-vs-model divergence.
6. **Film & Play Lab** — authorized watch-only video references, play observations, formation/tendency analysis, and blind-learning controls. Never imply automated video access unless permitted and verified.
7. **Model Lab** — model versions, factor contributions, simulations, calibration, backtests, and model-to-model comparison.
8. **Track Record** — immutable forecast history, graded results, calibration, Brier score, log loss, and sample sizes.
9. **Alerts & Watchlists** — selected teams, players, markets, injury/news changes, line movement thresholds, and model changes.
10. **Settings & Data Health** — provider status, timestamps, data freshness, entitlements, privacy, and preferences.

## Main desktop layout
- Left navigation: Command Center, Game Center, Player Lab, Prediction Board, Market Intelligence, Film & Play Lab, Model Lab, Track Record, Alerts, Settings.
- Top utility bar: sport/league selector, date selector, search, data freshness indicator, notifications, account.
- Main content: responsive cards and tables. Dense data tables belong on analysis screens; overview pages prioritize readable summaries.
- Right contextual rail: LION explanation, alerts, data-quality warnings, and related model signals.
- Mobile: bottom navigation for Home, Games, Picks, Alerts, Profile; detail screens stack vertically and stat tables scroll horizontally.

## Visual design direction
- Distinct LION identity; dark graphite/navy foundation with restrained electric-blue or teal accents, high-contrast text, and neutral surfaces.
- Use green/red only for clearly labeled positive/negative values, never as the only indicator.
- Probability is always a percentage with a plain-language interpretation; confidence is separate from probability.
- Every metric has a tooltip/glossary definition and source timestamp.
- Avoid clutter, flashing animations, fake urgency, guaranteed-win claims, and misleading streak counters.
- Provide accessible contrast, keyboard navigation, responsive layouts, and clear loading/empty/error states.

## Command Center wireframe
Header: LION / Sports Intelligence | sport selector | date | data status

Summary strip:
- Games in view
- Forecasts published
- Model/data health
- Alerts requiring review

Main board:
- Game card: matchup, start time, venue, availability status
- LION win probability for each side
- Projected score and spread/total estimates where supported
- Market consensus and best available line, only if licensed feed exists
- Model-vs-market difference
- Uncertainty label and data freshness
- Open Game Center action

Secondary panels:
- Top model disagreements (not automatically “best bets”)
- Player availability changes
- Significant line movement
- Recently locked forecasts

## Game Center screen
1. Matchup header with team identities, start time, venue, weather for outdoor games, and provider freshness.
2. Three-way comparison: LION probability, no-vig market probability, and market-implied price.
3. Score, spread, and total distributions, not just one point estimate.
4. Team comparison: offense, defense, efficiency, pace, situational splits, strength of schedule, rest/travel, injuries.
5. Matchup factors: line play, pressure, coverage, run defense, red-zone performance, turnovers, coaching tendencies, special teams, surface/weather.
6. Video/play evidence panel only when permitted viewing and authorized analysis access are confirmed.
7. Agent consensus: independent agent outputs, disagreements, evidence citations, and EIB verification status.
8. Forecast lock card: timestamp, model version, input snapshot/hash, probabilities, immutable status.
9. After the event, a separate evaluator grades the locked forecast and updates Track Record. Prediction agents must not receive final results before lock.

## Player Lab / prop analysis
Configurable table columns:
- Player / team / opponent / position
- Market and line
- LION projection and distribution
- Model probability of over/under
- Market implied probability and no-vig probability
- Estimated edge, with formula defined
- Recent samples (L5/L10/season) and sample size
- Comparable-opponent or role-adjusted hit rate
- Opponent matchup / defensive allowance
- Usage, snaps, routes, targets, carries, red-zone share as relevant
- Injury/availability and role-change flags
- Data timestamp and source

Do not rank a player solely by recent hit rate. Show sample size, role context, uncertainty, and whether the market line is stale.

## Prediction Board
Filters: sport, league, date, market, confidence band, minimum sample size, model version, data freshness, and watchlist.

Each forecast row:
- Event and market
- Forecast selection
- LION probability
- Market/no-vig probability
- Difference in percentage points
- Model uncertainty
- Model version and forecast lock timestamp
- Evidence summary
- Status: preliminary, locked, graded, void
- Explanation link

Sort options: start time, probability, model-market disagreement, uncertainty, and recently updated. Do not sort by an undefined confidence star.

## Market Intelligence
- Compare available sportsbook prices only from licensed/authorized data providers.
- Normalize odds formats and calculate implied probability.
- Remove vig only when enough comparable outcomes are available; disclose method.
- Show opening/current/closing line and timestamped movement.
- Calculate expected value only from a calibrated probability and comparable price; expose formula and assumptions.
- Distinguish market movement from model evidence. A line move is not proof of a sharp wager.
- Do not present arbitrage or positive-EV alerts as guaranteed profits.

## Model Lab and auditability
- Model cards: purpose, supported leagues/markets, training window, features, exclusions, version, owner, release timestamp.
- Performance: accuracy, calibration curve, Brier score, log loss, score error, spread/total error, and confidence intervals.
- Segment results by sport, league, market, season, and probability bucket.
- Compare champion/challenger versions using identical out-of-sample periods.
- Preserve historical forecasts and model versions; never overwrite past predictions after outcomes become known.
- Record missing data and degraded-mode decisions.

## LION architecture mapping
- **BERGAN**: single API gateway, authentication, provider adapters, normalized contracts, caching, rate limits, and audit events.
- **LION Central Intelligence**: coordinates requests and routes work across engines; no disconnected dashboards.
- **BAI Level 2**: independent mathematical research and discovery; may propose new features/structures but cannot silently alter production model outputs.
- **AIOE**: optimization, calibration, model selection, and compute scheduling.
- **AIDRA**: code/model diagnostics, test generation, and repair proposals.
- **EIB**: data-quality gates, forecast validation, permission checks, blind-learning enforcement, and release approval.
- **SHI-LANG**: typed, versioned agent messages with trace IDs and schema validation.
- **Sports agents**: sport-specific feature extraction and model proposals; each returns evidence, uncertainty, and provenance.
- **Film/play analysis**: observational evidence only from permitted sources and workflows. Video access is separate from public metadata discovery.
- **Android client**: retain native Kotlin/Jetpack Compose. A responsive web dashboard is an additional client of the same BERGAN APIs, not a replacement or fork of the intelligence stack.

## Proposed API contract families
Check existing route implementations before adding endpoints; do not duplicate existing functionality.
- GET /api/v1/board?league=&date=
- GET /api/v1/games/{game_id}/analysis
- GET /api/v1/games/{game_id}/forecast
- GET /api/v1/players/{player_id}/projections?game_id=
- GET /api/v1/markets/board?league=&date=&market=
- GET /api/v1/models/registry
- GET /api/v1/models/performance?model_version=&league=&market=
- GET /api/v1/forecasts?status=&league=&date=
- POST /api/v1/forecasts/{forecast_id}/lock (server-side immutable lock; idempotent)
- GET /api/v1/forecasts/{forecast_id}/audit
- GET /api/v1/data-health
- GET /api/v1/alerts

All responses include as_of, source, freshness_seconds, model_version where applicable, trace_id, and explicit missing/degraded indicators. Never expose provider secrets to clients.

## Core data objects
- Game, Team, Player, Venue, WeatherObservation
- ProviderSnapshot (source, retrieved_at, freshness, payload_hash)
- MarketQuote (book/provider, market, selection, line, odds, observed_at)
- ModelVersion (version, model card, training window, status)
- Forecast (event, market, selection, probability, distribution, uncertainty, factors, created_at, model_version, status)
- ForecastLock (forecast_id, locked_at, input_snapshot_hash, immutable_payload_hash)
- Evaluation (forecast_id, outcome, graded_at, scoring metrics, evaluator_version)
- AgentEvidence (agent_id, claim, feature values, source references, confidence, trace_id)
- AlertSubscription and AlertEvent

## Blind-learning and evaluation security rules
- Prediction service has no access to result-bearing endpoints or postgame data before forecast lock.
- Evaluator service is a separate permission boundary and only receives locked forecast IDs.
- Before lock, sanitize video metadata, filenames, captions, scoreboards, commentary, and API payloads that can reveal outcomes.
- Store a timestamped input snapshot/hash and immutable forecast payload.
- Enforce append-only forecast history. Corrections create a new version; never rewrite the original.
- Add tests proving pre-lock prediction requests cannot query final scores or evaluator data.
- Do not claim automated video watching is operational until a rights-cleared playback path and technical access are both verified.

## Phased implementation
### Phase 1 — Product foundation
- Confirm responsive web frontend stack and authentication.
- Build navigation, Command Center shell, design tokens, and reusable game/forecast cards.
- Connect only existing BERGAN endpoints; label demo/unavailable data honestly.

### Phase 2 — Game Center and Prediction Board
- Normalize schedules, team/player IDs, odds, forecasts, and timestamps.
- Build matchup comparisons, probability displays, filters, and forecast explanations.

### Phase 3 — Player Lab and Market Intelligence
- Add player usage/matchup context, line comparison, no-vig calculations, and line movement.
- Gate every field by actual provider entitlement and freshness.

### Phase 4 — Model Lab, immutable tracking, and blind evaluation
- Lock forecasts, preserve versioned inputs, evaluate after lock, publish calibration and performance.
- Add EIB adversarial tests and audit trail.

### Phase 5 — Film & Play Lab
- Integrate only rights-cleared playback/analysis access.
- Keep watch-only source discovery separate from automated computer-vision ingestion.
- Maintain the prediction/evaluator information barrier.

### Phase 6 — Cross-sport expansion
- Reuse normalized contracts and UI patterns for NFL, NBA, NHL, MLB, college football, and other supported sports.
- Build sport-specific analysis panels without fragmenting the product.

## Acceptance criteria
- One LION identity, one shared backend, one normalized data model, multiple clients.
- No fabricated live values; every data point has provenance and freshness.
- Probability, confidence, uncertainty, and market edge are separate fields.
- Every published forecast is timestamped and immutable.
- Blind-learning tests demonstrate no result leakage before lock.
- Model performance includes losses, sample sizes, calibration, and scoring metrics.
- Web and Android clients use the same BERGAN APIs and permissions.
- No automatic bet placement or guaranteed-win claims.
