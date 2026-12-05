# LION NFL video and blind-learning source integrations

This change adds an authorization-aware source registry to BERGAN. It does not
pretend that NFL+ is a public bot API, that NFL Films footage is licensed, or
that an API credential grants video rights.

## Public archive discovery links (watch-only until rights are verified)

These sources can be cataloged as public discovery links. The catalog must
store source name, public page URL, visible game title/date/teams when available,
source attribution, and retrieval timestamp. It must not download, mirror,
transcode, scrape around access controls, or submit video bytes to LION unless
the specific footage and access method are authorized for automated analysis.

1. **Pro Football Archive** — https://www.pro-football-archive.com/
   Public directory of historical game-video links, many hosted by third
   parties. Use as a discovery index, not proof that each linked upload is
   authorized for automated reuse.
2. **GridironClassics** — https://gridironclassics.pairsite.com/
   Public listings and embedded/link-outs for classic football games. The site
   says it generally lists videos hosted elsewhere and cannot guarantee
   continued availability. Treat every linked video as third-party content.
3. **Classic NFL Football** — https://www.youtube.com/@classicnflfootball783
   Public YouTube channel for discovery and manual viewing. Do not download or
   extract streams through unofficial methods.
4. **NFL Throwback (official)** — https://www.youtube.com/@NFLVault
   Official NFL historical channel. Public viewing is not blanket permission
   for automated copying, model training, or commercial analysis.
5. **NFL (official)** — https://www.youtube.com/@NFL
   Official NFL channel for public viewing and discovery. Use only authorized
   YouTube playback/API methods and respect YouTube and NFL terms.

The YouTube channels can contain retrospective titles, highlight edits,
commentary, captions, thumbnails, or descriptions that reveal the outcome.
They are therefore not automatically safe inputs for a blind prediction agent.
A human may use the public player to watch; automated prediction ingestion stays
off until rights and a compliant delivery method are confirmed.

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

For every game, prediction agents should emit a structured pre-outcome record:
game identifier, timestamp, model/version, predicted winner, confidence
percentage, optional spread/total probabilities, evidence features, and
uncertainty. This is a forecast record, not an instruction to place a wager.
Do not automatically place bets. If the user later chooses to bet, they must
make that decision independently after reviewing risk and applicable law.

This registry intentionally leaves `video_ingestion_enabled` false until
provider authorization, technical documentation, and an audited blind-learning
pipeline are in place. A configured key is not proof of licensing or feed
entitlement.
