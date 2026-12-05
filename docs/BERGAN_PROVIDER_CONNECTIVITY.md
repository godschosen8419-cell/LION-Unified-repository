# BERGAN provider connectivity

BERGAN exposes two operational endpoints:

- `GET /api/v1/providers/catalog`: lists provider hosts, exact probe destinations, auth methods, required environment-variable names, docs links and free-access notes. It never exposes secret values.
- `GET /api/v1/providers/connectivity`: makes live outbound HTTPS requests using the shared pooled transport and reports reachability, HTTP status, latency, configured credential state and a SHA-256 response fingerprint where a successful payload was returned.

## Deploy

The Render service starts from the repository root with `uvicorn app.main:app`. Deploy this branch through a reviewed pull request. The new router is additive and does not replace existing sports, weather, signal or EIB routes.

## Configure credentials

Set credentials only in Render > BERGAN service > Environment:

- `ODDS_API_KEY`
- `SPORTS_DATA_API_KEY`
- `WEATHER_API_KEY`
- `GEMINI_API_KEY`
- `OPENAI_API_KEY`
- `WATCHMODE_API_KEY`

No-key sources (NOAA/NWS, Open-Meteo, MET Norway and the current ESPN public scoreboard endpoint) are contacted without API credentials. Follow each provider's usage and licensing conditions. In particular, Open-Meteo's free endpoint is for non-commercial use; use a commercial plan for commercial operation. NOAA API data is free, subject to reasonable rate limits.

## Operational sequence

1. Call `/api/v1/providers/catalog` to discover provider addresses and auth requirements.
2. Call `/api/v1/providers/connectivity` to establish real outbound connections and measure responses.
3. Call the existing `/api/v1/providers/verify` for the detailed Odds API, SportsDataIO and Gemini credential checks.
4. Call the actual data routes (for example `/api/v1/weather/current` and `/api/v1/market/events`) to validate product-level data access.
5. Submit source observations to EIB only after an adapter has independently validated the provider response, normalized claims, calculated payload hashes and signed observations using the server-side EIB secret.

A 2xx response is connectivity evidence, not proof of correctness, product entitlement or independent corroboration. Never promote data to VERIFIED from a health probe alone.
