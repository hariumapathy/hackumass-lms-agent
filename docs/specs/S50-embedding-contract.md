# S50 — Explicit embedding identity and valid vector contract

**Status:** Done — merged to `main` on 2026-12-02 via [PR36](https://github.com/hariumapathy/hackumass-lms-agent/pull/36). Deployment/remaining gates: [launch readiness](../deployment/launch-readiness.md).

**Implementation checkpoint (historical):** Implemented/verified on `codex/s50-embedding-contract`, based on verified S49; unmerged.
First narrow RS07 feature; persisted index identity/filtering/backfill is the next feature.

## Spec

Expose a deterministic, immutable descriptor/fingerprint of the effective embedding provider,
model/algorithm, endpoint adapter, dimensions, task policy and normalization version. Credentials
must never affect or appear in that identity. Fake/Gemini identities must differ; two API keys for
the same effective configuration must match. Keep Gemini and its existing request settings.

Reject malformed service responses or invalid vectors before Storage upload or DB publication:
wrong count/dimensions, mixed/duplicate/out-of-range response indices, non-numeric/boolean,
non-finite, zero and non-unit output at persistence. Normalize valid provider vectors once;
never silently truncate or pair one input with a different output. Fail with safe configuration
errors containing no input/provider response/key. Cached existing evidence survives failure.

## Test cases

- S50-T01: deterministic secret-independent identities, Fake/Gemini distinction, immutable metadata
  and changed model/dimension/task/normalization produce a different fingerprint.
- S50-T02: mocked malformed count/index/vector responses fail safely; unordered valid indexed
  responses preserve input order and Gemini's index-free ordered response remains supported.
- S50-T03: wrong shape/non-finite/zero/non-unit vectors cannot be serialized to pgvector.
- S50-T04: a bad processor provider result performs no upload/chunk/pointer switch; finite retry
  classification and existing cached evidence remain intact.
- S50-T05: full/static tests and before/after local dev/server smoke pass; no public API changes.

## Design plan

Add a frozen public-metadata-only EmbeddingIdentity with canonical serialization/hash and
properties on the two existing providers. Protocols expose the descriptor. Separate response
validation/normalization from persistence validation. Validate batch cardinality and normalized
vectors in the processing `_embed` boundary before upload; validate serialization as a final
guard. Strictly handle all-present integer indices versus all-absent Gemini-compatible indices.
No new dependency, provider, paid call or database migration.

## Implementation plan

1. Record baseline dev/API, pause worker; write/run failing identity/provider-response/vector and
   processor-no-upload regressions using fake providers/mock HTTP.
2. Implement descriptor and validators, integrate provider/processor/serialization boundaries.
3. Run focused/full/static checks, review, reload the API/dev server and smoke actual UI/API.
4. Commit/push on this branch and open a stacked PR against S49. Keep main unchanged.

## Limits / acceptance

S50-T01–T05 verified:24 new regressions, full794 backend pass/1 optional Storage skip,102
frontend/6 browser tests, lint/format/types green. Baseline dev3001 returned200; API was reloaded
and desktop/phone dev sign-in controls/overflow passed after the change. Health200 and
unauthenticated account401; worker paused for fixtures and restarted afterward. Independent
feature review found no blocker. No paid-provider/live-platform check or migration was performed.

This descriptor is not yet stored on chunk rows and does not fix legacy fake/real mixing
by itself. The next feature must bind persisted/query generations and safely migrate/backfill
before claiming RS07 complete. Do not automatically re-embed private data or guess old provenance.
