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

Set provider credentials only in Render environment secrets when integrations are ready: `ODDS_API_KEY`, `SPORTS_DATA_API_KEY`, `WEATHER_API_KEY`. Never commit secrets or place them in the Android app.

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
