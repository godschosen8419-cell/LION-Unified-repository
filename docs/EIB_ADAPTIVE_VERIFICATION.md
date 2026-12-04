# EIB Adaptive Verification Policy 2.0

## Purpose
EIB distinguishes endpoint connectivity from evidence trust. A responding API is not proof that its data is accurate. Missing conventional verification is also not proof that the data is false.

## Evidence tiers
- **VERIFIED** — at least two independent provider groups corroborate the same normalized claim through fresh successful HTTPS observations, and both provider identities are confirmed by valid server-side HMAC attestations tied to the provider, URL, timestamp, response status, independence group and payload hash.
- **CORROBORATED** — at least two independent provider groups corroborate the same normalized claim through fresh successful HTTPS observations, but identity confirmation is incomplete.
- **PROVISIONAL** — one eligible provider observation exists; usable only for restricted analysis.
- **UNVERIFIED** — no eligible supporting observations; investigation only.
- **CONFLICTING** — material disagreement is known; quarantine for conflict review.

Mirrors or providers sharing an upstream source must share an independence group and cannot be counted as independent corroboration. Different normalized claim fingerprints trigger CONFLICTING status and quarantine; endpoint health without a claim payload is not corroboration.

## Data-use boundaries
Provisional and corroborated data can be collected, inspected, compared, and used in explicitly labeled restricted analysis. They cannot be represented as verified or independently authorize predictions, scoreboard publication, or other consequential outputs. A verified evidence tier is necessary but not sufficient for release; model calibration, end-to-end gates, and human review remain separate controls.

## Adaptive verification
EIB exposes an initial verification-method catalog for provider identity, independent corroboration, freshness, payload integrity, schema/entity matching, conflict analysis, and historical replay. New methods must be versioned and tested against known fixtures. Configure `EIB_ATTESTATION_SECRET` in the backend secret store before any adapter can issue trusted attestations. EIB does not fabricate attestations, credentials, provider responses, or evidence.

## Current implementation limitations
This initial implementation assesses source observations supplied to the API. It does not autonomously crawl the internet, discover credentials, query arbitrary repositories, mutate production code, or persist an immutable audit ledger. Those capabilities require separately authorized connectors, a durable evidence store, resource limits, and a reviewed execution sandbox.
