# LION Self-Repair and Code Assimilation Engine

**Status:** Architecture baseline / implementation phase 1  
**Branch:** `feature/lion-self-repair-engine`  
**Release policy:** proposal-first; no production mutation without independent approval.

## Mission

Build a unified software reliability engine that can understand LION's intended architecture, inspect every registered component and connector, trace failures across boundaries, propose minimal repairs, validate them in isolation, and promote only evidence-backed changes.

This is not a permission-bypass or exploit system. It must use authorized repository, server, provider and runtime interfaces. It must never evade authentication, access controls, rate limits, licensing, or security policy. When access is missing, it reports the exact dependency and requests authorized access.

## Core architecture

1. **System Graph / Digital Twin** — versioned inventory of repositories, branches, services, routes, modules, jobs, connectors, schemas, dependencies, owners and consumers. Each edge records direction, contract, auth mode (never secret value), health probe, freshness objective and criticality.
2. **Evidence Collector** — gathers source snapshots, build/test results, deployment events, structured logs, health checks, provider response metadata and runtime traces. Every observation carries source, timestamp, correlation ID, version and integrity hash.
3. **Failure Correlator** — groups symptoms into a causal incident graph; distinguishes root cause, contributing conditions and downstream effects. It must not treat an HTTP 200 health check as proof of provider data correctness.
4. **Code Understanding Engine** — indexes symbols, call graphs, route registrations, configuration keys, data schemas, tests and deployment manifests. It compares implementation against architecture contracts and known-good revisions.
5. **Repair Planner** — generates ranked, minimal candidate patches with rationale, affected components, expected behavior, risk, rollback point and regression tests. It can recommend a new adapter or compatibility shim when a connector contract changes.
6. **Isolated Repair Workbench** — applies candidate patches only in a disposable branch/worktree or sandbox. Production files and running services are read-only during diagnosis.
7. **Validation Harness** — runs formatting, static analysis, unit/integration/contract tests, security checks, dependency checks, migration checks and end-to-end synthetic probes. It includes fault injection for timeouts, stale data, duplicate/out-of-order events, schema drift, rate limiting and partial outages.
8. **Independent Review / EIB Gate** — a verifier that did not author the patch checks evidence, diff scope, tests, security impact, calibration impact and rollback readiness. Failed or incomplete evidence blocks promotion.
9. **Controlled Promotion** — creates a pull request, waits for required CI and explicit approval, deploys to staging/canary, verifies health and business-level behavior, then promotes with rollback monitoring.
10. **Learning and Knowledge Store** — stores incident fingerprints, accepted/rejected repairs, test evidence, dependency versions and regression signatures. It learns patterns, not secrets; no unreviewed patch is automatically generalized into production.

## Repair lifecycle

`OBSERVE → REPRODUCE → LOCALIZE → EXPLAIN → PROPOSE → ISOLATED_PATCH → TEST → INDEPENDENT_REVIEW → PR → STAGING → CANARY → PROMOTE → MONITOR`

Any missing evidence transitions to `BLOCKED`, not `PASS`. Any regression triggers `ROLLBACK_REQUIRED`. The engine never marks a repair complete solely because a process starts or a health endpoint responds.

## Component boundaries

- **LION Central Intelligence:** orchestrates work and maintains the system graph.
- **BERGAN:** exposes authenticated diagnostics and service contracts; no secrets in responses.
- **AIDRA:** incident diagnosis, repair planning and isolated patch orchestration.
- **AIOE:** prioritizes tests and optimization opportunities; cannot silently alter model parameters.
- **BAI Level 2:** independent mathematical research; isolated from operational repair and never self-certifies.
- **EIB:** independent policy, security and release gate.
- **SHI-LANG:** versioned structured messages with trace IDs, schemas and explicit status.
- **Connector adapters:** one adapter per provider/service contract, with typed inputs/outputs, timeouts, retry/backoff, idempotency, rate-limit handling, circuit breaker, health probe and contract tests.

## Required invariants

- Preserve a known-good commit and immutable incident evidence before changing code.
- No direct writes to `main`; work on isolated branches and submit pull requests.
- No automatic production code edits, deploys, schema migrations or secret rotation.
- No secrets in logs, prompts, issue comments, test fixtures, Android clients or model context.
- Never substitute demo/mock data for live data without an explicit DEMO label.
- Preserve raw provider payloads where lawful and safe, with redaction and retention controls.
- Every generated patch must be minimal, attributable, reproducible and reversible.
- No agent can approve its own patch. EIB must review independent evidence.
- Do not bypass provider authentication, permissions, paywalls, rate limits or other controls. Build authorized adapters or report missing access.
- Keep the existing calibration-first scoreboard/prediction gate intact.

## LION first implementation targets

1. Establish a machine-readable service/connector registry from actual code and deployment configuration.
2. Add read-only probes for BERGAN health, broadcast ingestion, provider verification, Gemini health and pipeline status.
3. Correlate the Android scoreboard contract with backend event schemas and source freshness.
4. Add connector contract tests and failure simulations.
5. Add a repair proposal API that emits a patch plan and evidence bundle but cannot apply or deploy it.
6. Add branch/PR workflow and independent EIB validation.
7. Only then consider narrowly scoped, policy-limited automated patching in disposable branches.

## Definition of done

A repair is complete only when the original failure is reproduced, the root cause is documented, a minimal patch passes all required tests, an independent reviewer approves the evidence, staging/canary behavior matches the contract, production monitoring remains healthy, and rollback is available. Otherwise the state remains `BLOCKED` or `DEGRADED`.

## Initial repository findings (baseline)

- BERGAN is deployed on Render and the Android client source points to the BERGAN production URL.
- The Android board currently consumes broadcast event metadata; odds and confirmed starters are explicitly shown as not connected in the current screen.
- Provider verification endpoints exist, but code presence is not proof of successful upstream authentication.
- The current pipeline describes BAI as partial, AIOE as advisory, AIDRA as diagnostics-only, EIB as an active gate, and SHI-LANG as schema-active.
- The P0 calibration-first directive in Issue #7 remains mandatory.
