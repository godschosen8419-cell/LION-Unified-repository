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
- `GET /api/v1/providers/health` — provider credential readiness.\n- `GET /api/v1/eib/sources` — EIB's explicit source/host registry.\n- `POST /api/v1/eib/verify-data` — internal evidence verification; requires `EIB_INTERNAL_TOKEN` in backend secrets and the `X-LION-EIB-TOKEN` header.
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

Set `EIB_INTERNAL_TOKEN` and provider credentials only in Render environment secrets when integrations are ready: `ODDS_API_KEY`, `SPORTS_DATA_API_KEY`, `WEATHER_API_KEY`. Never commit secrets or place them in the Android app.

## Status
This is an initial backend foundation, not a completed production integration. Provider adapters, authentication, persistence, and the internal engine implementations remain integration work.