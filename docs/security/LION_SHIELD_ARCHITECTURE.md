# LION SHIELD — Defensive Security Architecture
Version: 0.1.0 (design baseline)
Status: proposed foundation; not deployed or security-certified

## Mission

Protect LION Unified Chat, BERGAN, EIB, SHI-LANG, provider integrations, data stores, CI/CD and the native Android client through defense in depth. The system is defensive only: detect, verify, contain, recover and learn from unauthorized access attempts without disrupting legitimate users or upstream providers.

## Security principles

1. Zero trust: authenticate and authorize every service-to-service and user-to-service request; network location alone grants no trust.
2. Least privilege: separate identities and permissions for each service, environment and operator.
3. Default deny: deny inbound routes and outbound destinations unless explicitly required.
4. Cryptographic agility: version algorithms, protocols and key identifiers; support controlled migration without custom cryptography.
5. Fail closed for privileged actions: missing, invalid, expired or unverifiable identity must not authorize sensitive operations.
6. Observable security: structured, privacy-minimized, tamper-evident audit events with correlation IDs and synchronized timestamps.
7. Safe containment: automated blocking must be evidence-based, time-limited, reversible and must preserve known health checks and authorized provider paths.
8. No security theater: never label a service secure, FIPS validated, quantum safe or military grade without evidence and applicable validation.

## Cryptographic baseline

### Conventional protection
- TLS 1.3 preferred for all external and internal transport; TLS 1.2 only where required for compatibility with strong approved cipher suites.
- AES-256-GCM for application-level authenticated encryption when data-layer encryption is required.
- SHA-384 or SHA-512 for integrity digests where a cryptographic digest is required.
- Use operating-system CSPRNGs and mature, maintained cryptographic libraries.
- Never implement ciphers, key exchange, signature schemes, random generators or certificate validation from scratch.

### Post-quantum readiness
Align the migration target with NSA CNSA 2.0 and NIST FIPS standards:
- ML-KEM-1024 (FIPS 203) for key establishment.
- ML-DSA-87 (FIPS 204) for digital signatures.
- AES-256 and SHA-384/SHA-512 for symmetric encryption and hashing.
- Evaluate hybrid classical + post-quantum key establishment during transition where supported by audited TLS libraries and both endpoints.
- Use post-quantum signatures for artifacts only after library, format, interoperability and verification testing.

Do not claim post-quantum protection merely because an algorithm name appears in configuration. Record the negotiated protocol, algorithm, library version and peer capability. Maintain conventional TLS 1.3 as the interoperable baseline until PQC support is available and tested end-to-end.

## Key management

- Keep provider keys, signing keys and encryption keys out of source code, Android builds, logs and client-visible responses.
- Use a managed secret store or KMS/HSM where available; restrict access by service identity.
- Separate keys by purpose, environment and service. Never reuse an encryption key as a signing or authentication key.
- Define generation, activation, rotation, revocation, backup, recovery and destruction procedures.
- Use short-lived service credentials and certificate rotation where infrastructure supports it.
- Support key identifiers and versioned envelopes so rotation does not require bulk plaintext exposure.
- Log key lifecycle events without logging key material.
- Require dual control for high-impact production key changes where practical.

## Network defense

- Place BERGAN behind an authenticated ingress gateway/WAF or equivalent edge policy.
- Set inbound policy to default deny; explicitly allow only required routes, methods, origins and trusted service identities.
- Restrict administrative and diagnostic endpoints to authenticated operators.
- Apply outbound allowlisting for provider destinations; prevent arbitrary URL fetching and SSRF.
- Add request-size limits, timeouts, concurrency limits, per-identity and per-route rate limits.
- Validate Host, Origin and forwarded headers; trust proxy headers only from known proxy hops.
- Keep health checks minimal and non-sensitive.
- Do not expose interactive API documentation or debug endpoints in production unless authenticated and intentionally enabled.
- Avoid IP-only trust. IP reputation is a signal, not identity.

## Identity and authorization

- Use OAuth 2.1/OIDC-compatible identity for users where appropriate; require MFA for privileged operator access.
- Use workload identities and mutual TLS for service-to-service communication when supported.
- Use short-lived, audience-bound, scoped tokens; validate issuer, audience, expiry, not-before, signature and key ID.
- Apply role- and attribute-based authorization at each sensitive route.
- Separate read, write, administrative, secret-management and deployment permissions.
- Require explicit authorization for sensitive actions and record actor, scope, reason and result.

## SHI-LANG message security

Every inter-service envelope should include:
- protocol version, sender and recipient identities;
- issued-at and expiry timestamps;
- unique message ID and correlation/trace IDs;
- audience and allowed action/scope;
- payload digest and signature/MAC;
- key ID and algorithm suite identifier.

Receivers must validate signature/MAC, sender authorization, recipient, expiry, replay cache and payload digest before processing. A valid signature proves possession of a key, not that the payload is true; EIB still verifies data provenance and independent corroboration.

## Threat detection and incident response

Emit structured events for:
- failed or malformed authentication;
- invalid signatures, expired tokens and replay attempts;
- unexpected routes, methods, payload sizes and request rates;
- provider authentication failures and unusual outbound destinations;
- privilege changes, secret access, deploys and configuration changes.

Each event should carry timestamp, request/correlation ID, route, method, result, authenticated principal (if known), source address as observed by a trusted proxy, user agent, rule ID and response status. Redact credentials, cookies, authorization headers, personal data and sensitive payloads.

Response tiers:
1. Observe and enrich.
2. Challenge or throttle repeated suspicious behavior.
3. Temporarily quarantine a confirmed abusive identity or source.
4. Revoke compromised credentials and isolate affected workload.
5. Restore known-good configuration and verify integrity.
6. Preserve evidence and add regression tests.

Automated blocking must be bounded, reversible, auditable and protected against attacker-induced denial of service. Never automatically block a broad cloud-provider network based only on one failed request.

## EIB security verification

EIB should report separate verdicts:
- transport security verified;
- peer identity authenticated;
- authorization passed;
- payload integrity verified;
- source provenance verified;
- independent corroboration passed;
- freshness passed;
- release authorized.

No single check substitutes for another. A successful HTTPS response does not prove data accuracy. An authenticated provider does not establish independent corroboration. Missing evidence means HOLD / NOT VERIFIED.

## Supply chain and build integrity

- Pin dependencies and use lockfiles; scan dependencies and container images.
- Generate an SBOM for releases.
- Sign release artifacts and verify signatures before deployment.
- Protect GitHub Actions with least-privilege tokens, pinned actions and protected branches.
- Require tests, code review and security checks before production merge.
- Scan for secrets and revoke any exposed credentials immediately.
- Separate build, staging and production identities and secrets.

## Storage and Android

- Encrypt sensitive server-side data at rest using managed platform/KMS encryption; use application-level envelope encryption for especially sensitive fields.
- Keep master keys outside databases and application containers.
- On Android, use Android Keystore-backed keys, hardware-backed storage when available, and encrypted local storage for sensitive data.
- Never embed provider API keys, EIB signing secrets or server master keys in the APK.
- Pinning may be used only with a safe certificate/key rotation and recovery plan; do not ship brittle pinning that can permanently strand clients.

## Deployment sequence

1. Inventory routes, current auth, secrets, dependencies, proxy topology and outbound calls.
2. Add structured security logging and tests first.
3. Implement shared authentication/authorization middleware with explicit public health-check exceptions.
4. Add ingress and egress controls without locking out known-good operators or provider integrations.
5. Add service identities and signed SHI-LANG envelopes.
6. Add key lifecycle automation and PQC-capable crypto abstraction.
7. Add EIB security verdicts and fail-closed release gates.
8. Test in staging; run SAST, dependency, secret, DAST, API authorization, replay and rate-limit tests.
9. Deploy progressively with rollback and verify live behavior.
10. Commission an independent security review before claiming production assurance.

## Acceptance criteria

- Unauthenticated requests cannot access protected endpoints.
- Each protected route has an explicit authorization policy and negative tests.
- No secrets appear in repository, APK, logs, API responses or build artifacts.
- Invalid, expired, wrong-audience and replayed tokens/messages are rejected.
- Outbound requests are constrained to documented destinations.
- Rate limits and request-size limits work under load.
- Logs allow incident reconstruction without exposing secrets.
- Key rotation and revocation are tested.
- EIB holds on missing provenance, stale data, invalid integrity or insufficient corroboration.
- Rollback and recovery are demonstrated.
- PQC is reported as enabled only when negotiated and verified end-to-end.

## Current status

This document is an architecture baseline committed on a feature branch. It is not an implementation, deployment, FIPS 140-3 validation, NSA approval, or certification. Production changes require code, tests, staging verification and an approved rollout.
