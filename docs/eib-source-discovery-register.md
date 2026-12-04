# EIB Source Discovery Register

This is a discovery register, not an authorization or production-readiness list. A source is eligible for EIB use only after its endpoint is probed, response schema is validated, freshness is measured, access terms are reviewed, and facts are corroborated where required.

## Candidate public and open-data surfaces

| Source | Coverage / purpose | Access posture | EIB treatment |
|---|---|---|---|
| [SportsDataverse](https://github.com/sportsdataverse) | Open R/Python/Node ecosystem; multi-league schedules, play-by-play, box scores, rosters, and models | Community-maintained clients and release datasets; each underlying upstream retains its own auth and terms | High-value adapter discovery map; validate each upstream independently, not as one source |
| [sportsdataverse-js source matrix](https://js.sportsdataverse.org/docs/sources) | Documents source families, endpoint coverage, auth requirements, and parser parity | Mixed: public endpoints, API keys, subscriptions, and login-based access | Use matrix to generate candidate connectors; do not infer trust from wrapper availability |
| [MLB Stats API](https://statsapi.mlb.com) | MLB schedules, game feeds, box scores, player/team records | Publicly reachable endpoints; external use terms and stability must be checked | Candidate league-origin data; compare with a second independent feed |
| [NHL APIs](https://api-web.nhle.com) | NHL game feed, stats, records, and tracking surfaces | Public endpoints; verify terms and schema stability | Candidate league-origin data; capture endpoint version and retrieval time |
| [NBA Stats](https://stats.nba.com) | NBA historical and analytical statistics | Public-facing but access may be WAF-gated; community clients are not official guarantees | Candidate only; never bypass access controls; require fallback provider |
| [NOAA NWS API](https://www.weather.gov/documentation/services-web-api) | Official US weather observations and forecasts | Public government API; use required User-Agent and respect rate guidance | Preferred US weather corroboration source |
| [Open-Meteo](https://open-meteo.com/en/docs) | Forecast and current weather aggregation | Public endpoint; attribution/licensing requirements apply | Secondary weather source; compare with NOAA where available |
| [The Odds API](https://the-odds-api.com) | Sportsbook odds and markets | Account credential and plan required | Market prices only after provider authentication and market/event timestamp checks |
| [SportsDataIO](https://sportsdata.io/developers) | Scores, stats, injuries and other sports feeds | Account key; access tier determines whether data is real-time or trial/delayed | Do not treat trial/scrambled data as live production evidence |

## Required source record

For every connector, BERGAN should record: stable provider ID, canonical hostname, endpoint path (never credential-bearing URL), provider response status, authentication result, retrieval timestamp, provider event ID, schema/version, record count, pagination/completeness evidence, payload SHA-256, and terms/licence review status.

The POST /api/v1/eib/verify-data route is fail-closed and requires the server-side EIB_INTERNAL_TOKEN through the X-LION-EIB-TOKEN header. The token must be stored only in backend secret storage. The internal pipeline calls the verifier directly; public clients must not be allowed to assert their own verification result.\n\n## Admission rules

1. A repository, package, or endpoint listing is a discovery lead, not proof that a live endpoint works.
2. A successful HTTP response is not automatically authenticated, complete, current, or licensed for the intended use.
3. Do not use undocumented endpoints as the sole source for high-impact facts.
4. Do not bypass WAFs, access controls, rate limits, or account restrictions.
5. For live scores, injuries, and bookmaker odds, require independent corroboration before downstream scoring. If a second independent source is unavailable, mark REVIEW_REQUIRED and block the prediction input.
6. Keep historical/training datasets separate from live data. Label delayed, replay, simulated, trial, and scrambled data explicitly.
7. Store secrets only in backend secret storage; never in source control, Android builds, URLs in logs, or evidence records.

## Discovery references

- SportsDataverse describes itself as an open sports-data ecosystem and publishes source freshness/status information: https://github.com/sportsdataverse
- The JS source matrix documents endpoint families, authentication and coverage: https://js.sportsdataverse.org/docs/sources
- SportsDataverse's Python documentation lists multi-league upstreams and dataset families: https://sportsdataverse-py.sportsdataverse.org/docs/intro
- Sportradar documents its MLB feed as an official real-time statistics provider; commercial access is required: https://developer.sportradar.com/baseball/reference/mlb-overview
- The NBA community catalog explicitly warns that open clients and reachable endpoints do not grant rights to collect, store, model, or republish data: https://github.com/JovaniPink/awesome-nba-data
