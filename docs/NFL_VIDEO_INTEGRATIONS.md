# LION NFL video and blind-learning source integrations

This change adds an authorization-aware source registry to BERGAN. It does not
pretend that NFL+ is a public bot API, that NFL Films footage is licensed, or
that an API credential grants video rights.

## New BERGAN endpoints

- `GET /api/v1/nfl-video/sources` — source directory, access requirements, and safe credential readiness flags.
- `GET /api/v1/nfl-video/readiness` — integration blockers and blind-learning policy readiness.

## Source roles

1. **NFL+** — consumer viewing/replay service. Do not automate extraction or
   ingest streams unless NFL explicitly grants the required rights and delivery
   method.
2. **NFL Films** — historical footage archive. Obtain a written license that
   explicitly covers AI/ML ingestion, computer vision, derived data, storage,
   retention, and internal use.
3. **NFL Cloud Video** — request official developer access, documentation,
   supported authentication, and permitted live/replay use from NFL.
4. **SportsDataIO** — existing BERGAN adapter uses `SPORTS_DATA_API_KEY`.
   Confirm NFL historical/live entitlements and whether trial data is scrambled
   before training or evaluation.

## Required server environment

- `SPORTS_DATA_API_KEY` — existing SportsDataIO adapter.
- `NFL_CLOUD_VIDEO_API_KEY` — placeholder for the credential format NFL
  supplies after approval; do not assume the authentication scheme until docs
  are received.
- `NFL_FILMS_LICENSE_REFERENCE` — internal license/contract reference only;
  do not store confidential contract text here.

Set values only in Render environment secrets or the chosen private backend
secret manager. Never put credentials in Android, Git, logs, or chat.

## Blind-learning controls required before video ingestion

The video-processing service must remove or isolate scoreboard/clock overlays
where they reveal outcomes, final-score graphics, result-bearing commentary,
captions, metadata, filenames, highlight labels, and postgame content. Prediction
agents receive only sanitized play footage and permitted pre-outcome context.
Each prediction must be durably stored and timestamped before a separate
evaluation service can access the result. The evaluation service must not share
outcome-bearing data with prediction agents.

This registry intentionally leaves `video_ingestion_enabled` false until
provider authorization, technical documentation, and an audited blind-learning
pipeline are in place. A configured key is not proof of licensing or feed
entitlement.
