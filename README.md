# LION Unified Chat — BERGAN Backend

This repository is the backend foundation for LION Unified Chat. It preserves the LION Unified Intelligence 1.0 architecture and provides the BERGAN FastAPI gateway that the native Kotlin/Jetpack Compose Android client will call.

## Architecture boundaries
- **BERGAN** — backend gateway, API boundary, configuration, and service orchestration.
- **BAI Level 2** — independent mathematical research and discovery engine.
- **AIOE** — optimization engine.
- **AIDRA** — development and repair engine.
- **EIB** — governance and supervision layer.
- **SHI-LANG** — agent communication layer.
- **Android client** — Kotlin/Jetpack Compose client of BERGAN; it is not replaced by this backend scaffold.

The registry documents responsibilities and current integration status. It does not claim that unuploaded engine implementations are complete.

## API
- `GET /health` — service health.
- `GET /api/v1/system/status` — safe readiness flags.
- `GET /api/v1/system/modules` — architecture registry.
- `GET /api/v1/providers/health` — provider credential readiness.
- `GET /api/v1/broadcasts/events` — sports schedules and event metadata.
- `GET /api/v1/broadcasts/network-sources` — public broadcaster listing discovery.
- `GET /api/v1/broadcasts/ingest/status` — sports-feed ingestion status.
- `GET /api/v1/sports/agents/status` — three-agent status.
- `GET /api/v1/sports/reports/latest` — latest agent reports.
- `GET /docs` — interactive API documentation.

## Local development
Python 3.11+:
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```
Interactive API docs: `/docs`.

## Render
- Runtime: Python
- Build: `pip install -r requirements.txt`
- Start: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- Health check: `/health`

Set required provider credentials only in Render environment secrets when integrations are ready: `SPORTS_DATA_API_KEY`, `WEATHER_API_KEY`. Never commit secrets or place them in the Android app. `ODDS_API_KEY` is not required; an odds/price feed may be connected only as an optional external benchmark for mathematical comparison.

## Status
This is an initial backend foundation, not a completed production integration. Provider adapters, authentication, persistence, and the internal engine implementations remain integration work.

## Private internal intelligence laboratories

The following workspaces are owner-only BERGAN routes. They are not customer-facing
website features. All routes inherit the global `X-LION-OWNER-KEY` middleware.

- `GET /api/v1/internal-labs/status` — readiness and internal-only visibility.
- `POST /api/v1/internal-labs/research/reviews` and `GET .../research/reviews` — record public/authorized competitor-pick methodology reviews and findings.
- `POST /api/v1/internal-labs/directives` — draft a proposed model directive.
- `POST /api/v1/internal-labs/directives/{id}/test` — record a baseline-versus-candidate test; minimum sample size is enforced.
- `POST /api/v1/internal-labs/directives/{id}/approve` — owner approval gate after a passing test. Approval records authorization; it does not silently mutate or deploy a model.
- `POST /api/v1/internal-labs/video/sessions` — register licensed historical footage with an explicit result-blindness attestation.
- `POST /api/v1/internal-labs/video/sessions/{id}/prediction` — lock an immutable prediction before outcomes can be revealed.
- `POST /api/v1/internal-labs/video/sessions/{id}/reveal-outcome` — evaluator-only post-lock outcome reveal and basic scoring.
- `GET /api/v1/internal-labs/video/sessions/{id}` — prediction/session view that never returns the raw outcome.

### Research and video safeguards

- Research is for internal evaluation of publicly documented or otherwise authorized pick methodologies; it is not a public product.
- Prediction inputs must exclude final scores, winner labels, scoreboard graphics, result-bearing overlays, commentary/result metadata, and filenames that reveal the outcome.
- Outcomes are stored separately and cannot be revealed until an immutable prediction is locked.
- Video rights must expressly permit the intended AI/ML processing. The API does not bypass subscriptions, licensing, or provider access controls.
- These routes currently use temporary in-memory storage. Restarting the service clears these records; durable database persistence and a licensed video ingestion/computer-vision adapter are still required.
- No autonomous model retraining, code mutation, or deployment occurs. Proposed directives require testing and owner approval, followed by a separate controlled release.


## Independent market intelligence (movement-first)

LION does **not** require sportsbook odds, an odds subscription, or an odds API key
to generate its own sports analysis. The prediction system is built from verified
sports data, historical performance, player/team statistics, tactical matchups,
game state, environment and calibrated internal models.

Market intelligence is a separate, optional comparison layer:
- `GET /api/v1/market-intelligence/policy` — describes the movement-first policy.
- `POST /api/v1/market-intelligence/analyze` — analyzes timestamped market line/value observations, movement speed, and cross-source disagreement.
- `POST /api/v1/sports/engines/compare` — can accept an optional reference price for a mathematical comparison; it is not a required input.
- Optional benchmark comparison is never allowed to overwrite LION's independent forecast.
- A spread/total/prop-line move is not converted into a probability unless a separately validated conversion model is supplied.
- The Odds API is marked as an optional benchmark provider, not a required prediction dependency.

The key research question is: **Where does LION's independently derived assessment differ
from the market's movement, and is that difference supported by stronger evidence?**


## Private Pregame Intelligence Lab website

BERGAN serves the owner-only browser workspace at `/api/v1/internal-labs/ui`.
It uses the same `X-LION-OWNER-KEY` access gate as the private APIs; it is not
a public registration or subscription site.

The workspace supports:
- Create and list historical pregame sessions.
- Record the scheduled start, evidence snapshot time, decision cutoff, source
  availability timestamps, snapshot SHA-256, and model version.
- Lock an immutable bot selection, probability, rationale, model version, and
  snapshot hash.
- Reveal and grade the outcome only after the prediction is locked.
- Inspect a prediction-facing session view that does not return the raw outcome.

Important implementation boundary: the current session store is in-memory and
is cleared on service restart. Snapshot hashes and evidence manifests are
submitted by the caller; production-grade trusted snapshot construction,
append-only durable persistence, independently authorized evaluator roles,
actual bot orchestration, and licensed video/data ingestion are still required.
The UI records bot predictions; it does not itself run the bots or watch footage.
For historical backtests, the recorded decision time is a simulated pregame
timestamp and must fall after the evidence snapshot and no later than the cutoff.


The native Android client also has a **LAB** navigation entry that opens the same
private BERGAN-hosted Pregame Intelligence Lab inside a WebView. The owner key is
entered in the app session and passed to the protected page; it is not hardcoded
into the APK. The WebView workspace and browser workspace use the same API and
session records. Android build verification for this branch is still pending.
