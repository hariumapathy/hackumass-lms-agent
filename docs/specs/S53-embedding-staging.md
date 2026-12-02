# S53 — Approved, bounded embedding staging

**Status:** Done — merged to `main` on 2026-12-02 via [PR39](https://github.com/hariumapathy/hackumass-lms-agent/pull/39). Deployment/remaining gates: [launch readiness](../deployment/launch-readiness.md).

**Implementation checkpoint (historical):** Implemented/verified (unmerged). Ready spec and current-feature design review preceded code.
**Branch:** `codex/s53-embedding-staging`, off S52 `6ac1972`. No main merge.

## Spec

Add operator-only `app embedding-backfill-stage` to prepare, not publish, embeddings for exactly
an approved S52 preview. Required: user UUID, explicit target-provider (fake/gemini), expected
preview digest and `--approve-embedding-spend`; optional course/count/byte limits match S52.
Invalid arguments fail before DB/provider construction. Fake target is development/test-only;
production staging refuses it before constructing Storage or opening DB. No implicit approval from an inventory.
Tests and this development session use only synthetic/fake providers; do not run against retained
private coursework or spend the configured Gemini key automatically.

The function accepts explicit target identity and a lazy provider factory, private Storage and
Fernet. Preflight key/Storage config and inspect existing artifact before paid calls. On an idle
autocommit dict-row connection, hold user_work and a nonblocking owner+digest session advisory
lock through all provider/Storage work. Rebuild S52 preview and require exact digest, scope,
target, generation, source/chunk/intent evidence and limits. Fetch only listed owned chunk texts
in one read-only repeatable-read snapshot, compare fresh metadata with the preview and SHA256 /
UTF-8 byte counts before calls. Do not download source platforms or read connector credentials.

Before/after each batch and Storage upload recheck provider identity and exact fresh preview.
Check identity after awaited freshness reads immediately before admitting external work. Copy
validated batch vectors and validate the complete set before synchronous encryption so retained
mutable provider lists cannot poison an earlier batch.
Replay also rechecks fresh preview/generation after downloading the cached artifact.
Already-admitted remote requests may finish after a source changes; stale results never report
successful staging. Validate all returned vectors with S50; no label inference. Batches at most100,
max500 chunks/10MiB input using S52 caps,175s external-work budget plus at most5s cleanup,
Gemini max_retries=0. Connection/setup/lock release are outside that work budget; CLI connect
and each DB statement have separate5s timeouts. These are
input/call bounds, not a dollar-price guarantee. Zero candidates means success without provider or
Storage writes. Lost failed attempts may need paid work again after explicit operator retry.

Stage encrypted JSON only under `users/{owner}/embedding-staging/v1/{digest-suffix}/stage.fernet`
in existing private materials bucket, non-upsert. Envelope version1 includes complete approved
preview, captured target descriptor/fingerprint and ordered {chunk_id, vector} entries. No raw
text/source URLs/credentials; only encrypted vectors and approved private metadata. Cap encrypted
artifact32MiB; enforce Content-Length and incremental streaming cap before decrypt/JSON. Use only trusted generated path, never an operator-supplied path. This falls under
existing clear-data file-prefix purge; no SQL schema/public API/seed/SSE change. Live chunk IDs,
text/vector/fingerprint/current flags/material versions and intents/stops remain untouched.

Same-plan replay reads/decrypts the artifact and validates complete owner/preview/target, exact
ordered chunk IDs and strict vectors before returning success with no provider call. Corrupt or
wrong-key artifacts fail closed, never silently overwrite/re-embed. Concurrent same-plan work
fails busy instead of spending twice. Only an upload attempted by this invocation is eligible for cleanup; corrupt pre-existing
artifacts are never deleted implicitly. A definite non-upsert409 conflict must not delete the
existing object; that attempt did not create it. An upload-time failure/cancellation/staleness attempts bounded
cleanup of that plan's exact prefix; a remote ambiguous upload or cleanup failure can leave an
unconfirmed object. A failed invocation never reports success; a later exact fresh replay may
validate a complete object without spending again. clear-data still purges the owner prefix. No external
I/O or DB transaction lock is held in a long SQL transaction.

Output is metadata-only {staged, reused, chunk_count, preview_digest, stage_path}; no vectors,
plaintext or credentials. All CLI runtime errors are fixed/sanitized, no traceback/SQL/DSN.
A stage is never execution authority or evidence it remains current later. Atomic live cutover,
rollback, long-term orphan reconciliation and UI consent are separate next features.

## Test cases (write/run red before implementation)

| ID | Expected behavior |
|---|---|
| S53-T01 | Required explicit approval, digest shape, limits/target/scope reject before spending |
| S53-T02 | Exact fresh preview required; stale/foreign/source/chunk/intent/generation changes fail |
| S53-T03 | Owned text captured in coherent snapshot, hashes/bytes match; no platform download |
| S53-T04 | Valid fake batches encrypted under owner prefix; live chunks/citations/stops unchanged |
| S53-T05 | Malformed/cardinality/identity drift/provider errors stop with no valid stage |
| S53-T06 | Verified replay calls no provider; corruption/wrong key/owner/target/IDs fail closed |
| S53-T07 | Same-plan concurrent request busy, cancellation/error releases barriers |
| S53-T08 | Source/deletion change during provider/upload suppresses success; scoped cleanup |
| S53-T09 | Zero candidates no embedding/upload; bounded calls/runtime/artifact; retries disabled |
| S53-T10 | CLI sanitized success/error and validation; full/static before/after real dev checks |

## Design plan

Private `app.db.embedding_staging` composes S52 metadata checks, shared account barrier and existing
session_lock. Private staging Storage protocol adds download to existing upload/delete_prefix;
SupabaseStorage already implements these operations. Deterministic SHA-derived prefix supports
replay; no arbitrary prefix deletion. Ciphertext integrity is Fernet authentication; envelope is
still validated against fresh DB metadata. Fresh checks bracket external effects, never authorize
future publication. Short read-only snapshot for text and metadata; no parent locks across remote
calls. CLI constructs Storage/Fernet from ignored config and a lazy get_embeddings(max_retries=0)
factory; never prints exception details. No dependency or public-contract additions.

## Implementation plan

1. Baseline setup/test and actual running dev/API/browser, pause worker for shared DB fixtures.
2. Write/run meaningful red tests from T01–T10. Implement smallest stage service and CLI.
3. Independent current-feature review; fix reproduced regressions. Full backend/frontend/browser,
   lint/types; restart/check real dev desktop/phone/API and worker after fixtures.
4. Update specs/index, progress/devlog, runbook/pitch/handoff; commit/push own branch and stacked
   draft PR against S52 for Hari. Verify latest CI; keep main unchanged.

## Acceptance / limits

Verified45 new cases:22 initial red before code plus8 additional reproduced review failures
(config/identity/vector mutation, conflict/semantic conflict and redirect transport). Full887
backend passed/1 optional Storage skip,102 frontend/6 browser, Make lint including format/pyright/
web lint/types green. Real local Storage synthetic smoke independently passed encrypted staging,
zero-provider replay, unchanged live evidence and account clear-data purge; temporary account and
objects cleaned. Real dev/API/browser before/after checks passed, desktop/375px phone controls and
overflow verified; API/worker restarted after fixtures. No further current-feature blocker found
in independent rereview. Public OpenAPI unchanged; no migrations/dependencies/public contract.
No paid model/platform calls or retained-account re-embedding are part of verification. Operator spend approval does not replace future student consent/retention policy.
A future cutover must independently revalidate every source/chunk/account/target and preserve
historical citations and rollback; decryptable staging alone does not grant that authority.
