# S51 — Persist vector identity and require matching query space

**Status:** Done — merged to `main` on 2026-12-02 via [PR37](https://github.com/hariumapathy/hackumass-lms-agent/pull/37). Deployment/remaining gates: [launch readiness](../deployment/launch-readiness.md).

**Implementation checkpoint (historical):** Implemented/verified on `codex/s51-index-provenance`, based on S50 `1659ac5`
(PR36 backend/web CI passed). Design discovery reviewed before implementation.

## Spec

Persist the S50 identity fingerprint only for vectors actually generated under that captured
provider identity. An additive nullable chunk column has no guessed default or backfill. All
legacy/direct-insert vectors remain unverified. Do not infer provenance from current settings.

Vector search requires both a query vector and its captured fingerprint, and compares only
matching chunk fingerprints before vector candidate ordering/limits. Unknown/wrong-space vectors
never participate. Lexical evidence remains available across identities with existing owner,
parent-presence and citation rules. Missing query identity means lexical-only, not a wildcard.
Capture identity before embedding and verify it stays the same before stamping/publishing; an
in-flight model/config change cannot relabel results. Preserve query failure→text-search fallback.

Unchanged text can reuse vectors only when every current chunk has the matching fingerprint.
Unknown/mixed/wrong identity raises a safe bounded configuration stop without embedding,
uploading, relabeling, flipping old chunks or reopening completed intents. An explicitly observed
genuine source change may generate new vectors normally. Historical citation/direct reads stay
available. Seed writers label only vectors generated in that execution, never existing data.

## Test cases

| ID | Expected behavior |
|---|---|
| S51-T01 | Additive nullable column/private model parity; old/raw rows remain NULL, no API identity exposure |
| S51-T02 | Matching vector-only hits; unknown/wrong identities excluded before limits, including crowding; no query fingerprint means no vector comparison |
| S51-T03 | Lexical unknown/wrong-space text remains eligible and user/presence/citation isolation holds |
| S51-T04 | Newly processed material/post and newly generated seed vectors receive the captured actual fingerprint |
| S51-T05 | Matching unchanged content reuses vectors; NULL/mixed/wrong content stops before embedding/upload and preserves old IDs/bytes/flags |
| S51-T06 | Provider identity mutation during embedding cannot stamp/publish old vectors as new; query falls back safely |
| S51-T07 | Existing vector fixtures explicitly exercise the matching-space path; full/static and before/after dev checks pass |

## Design plan

Add chunks.embedding_fingerprint nullable text without default/backfill (migration0009). Exclude
it from internal model serialization; preserve public ChunkRow/API/SSE shapes. Processing and seed
writers receive a fingerprint captured before their embedding calls, validate identity stability
and stamp it explicitly. Do not use a late settings/provider lookup to label a vector.

Bind query serialization and fingerprint together in an immutable internal result; extend the
private repository search with an optional explicit query_fingerprint. Missing vector/fingerprint
skips the vector branch. Its equality predicate belongs in vector SQL before LIMIT; lexical SQL
does not filter by vector identity. Keep owner/source eligibility predicates on both branches.

Extend current-content reuse inspection to require fingerprints while retaining logical version
and historical evidence semantics. Safe mismatch stops require explicit later migration/cutover;
never silently spend on re-embedding. No new provider/index/database service.

## Implementation plan

1. Baseline real dev/API200; pause worker. Add/run meaningful failing DB/vector/reuse/stamping
   and identity-race tests. Keep synthetic/raw fixtures NULL unless the test proves vector matches.
2. Apply additive0009 without reset; implement explicit writer/query identity plumbing and stops.
3. Verify full backend/frontend/static/schema/current-feature review and actual dev/API after reload.
4. Update docs/evidence, commit/push this feature and open stacked review against S50. Main unchanged.

## Limits / acceptance

All S51-T01–T07 cases verified:21 new regressions after16 initial failures and2 additional
unchanged-read identity races. Full815 backend pass/1 optional Storage skip;102 frontend/6 browser,
Ruff/format/pyright and web lint/types green. Private fingerprint absent from public OpenAPI.
Root independently reviewed code and the race fix; no remaining blocker found.0009 applied locally
without reset/backfill. Real dev/API and sign-in browser passed before; after reload desktop/375px
phone controls/overflow, health200 and unauthenticated account401 passed. Worker paused through
fixtures and restarted afterward. No paid-model/live-platform verification was used.

This is provenance enforcement, not backfill or full RS07 completion. Semantic search of
legacy/unverified vectors is intentionally unavailable until a separately planned, consented
backfill/cutover; lexical search stays usable. No paid-model/platform calls in tests, no automatic
private-data re-embedding, no claims about filtered HNSW recall/performance or answer quality.
