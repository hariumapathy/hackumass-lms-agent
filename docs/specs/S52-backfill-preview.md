# S52 — Bounded embedding-backfill preview

**Status:** Done — merged to `main` on 2026-12-02 via [PR38](https://github.com/hariumapathy/hackumass-lms-agent/pull/38). Deployment/remaining gates: [launch readiness](../deployment/launch-readiness.md).

**Implementation checkpoint (historical):** Implemented/verified (unmerged), design reviewed; `codex/s52-backfill-preview` off S51 `10cc9da`.

## Spec

Provide an operator-only, metadata-only preview of owned current chunks needing a selected
embedding identity. This is the first review step of RS07 backfill, not consent or execution.
Never call providers, download sources, access Storage/secrets, enqueue work, relabel vectors,
reset processing stops, or change any database row. No public endpoint, schema or UI change.

`app embedding-backfill-preview --user-id UUID --target-provider {fake,gemini}` optionally
accepts `--course-id UUID`, `--max-chunks` (default100, hard500), `--max-bytes`
(default1048576, hard10485760). Bounds are positive integers. Target description is derived
from the same public metadata as the actual adapters without constructing an adapter or needing
its key. Unknown owner/course and pending deletion fail with content-free errors.

Inspect one repeatable-read READ ONLY snapshot, statement timeout5s (also set at CLI connection scope for barrier/checkpoint reads). Explicitly join owner,
course and parent course; include only current chunks with live owned parents and NULL/different
fingerprints. Matching fingerprints, historical/removed/inconsistent/foreign rows are excluded.
Include changed/failed sources as advisory candidates, recording status and processing stops;
this preview does not declare them eligible for execution. Fetch at most max_chunks+1 metadata
rows. If either count or UTF-8 text-byte bound is exceeded, fail with no partial JSON, no whole
account totals or implied complete prefix. Narrow the course or increase within hard limits.

Output JSON includes version, owner/course scope, requested limits, target descriptor/fingerprint,
account deletion generation, snapshot timestamp and ordered candidate metadata: chunk/parent IDs,
source revision/hash, parent status/version, material processing status, current fingerprint,
SHA256 text hash and byte count. Post/material intent ID/revision, attempts/blocked reason are
snapshot metadata only; no encrypted payloads or exception strings. Hash text in SQL so Python
never fetches its raw value. Hash canonical metadata into a repeatable plan digest excluding only
snapshot time. No text, titles, body, source URLs, vectors, keys or passwords in output/errors. The public
adapter endpoint in the target descriptor is intentional.

Require a fresh autocommit idle connection. Hold the existing account work barrier through the
snapshot and a fresh generation check before returning. Pending deletion/generation changes
suppress the result; all locks release on exceptions. Data can change immediately afterward;
output is advisory, never an authorization or apply manifest. No file writer/apply flag.

## Test cases

| ID | Expected behavior |
|---|---|
| S52-T01 | Metadata target equals actual default adapter identity, without key/adapter construction |
| S52-T02 | Owned live current NULL/wrong candidates; matching/history/removed/foreign/inconsistent rows excluded |
| S52-T03 | Owner/course required and isolated; empty owned course valid; missing owner/course/pending deletion fail |
| S52-T04 | Exact count/byte bounds succeed, overflow fails without partial output; invalid/hard bounds rejected |
| S52-T05 | Output only safe metadata; SQL hashes UTF-8; no embedding, Storage, queue or row changes |
| S52-T06 | Stable digest excludes time, changes with evidence/target/scope/bounds; records stops without resetting |
| S52-T07 | Repeatable-read read-only snapshot, fresh deletion recheck and exception lock release; reject active transactions |
| S52-T08 | CLI JSON/errors sanitized; invalid args do not access DB; before/after dev/API/browser and regression/static checks |

## Design plan

Add pure `describe_embeddings(provider)` from adapter class metadata; provider runtime identities
continue to describe the actual instance. Add private `app.db.embedding_preview` with validated
limits, shared user_work barrier, a short read-only repeatable-read transaction and fixed bound SQL.
Use `extensions.digest(convert_to(ch.text,'UTF8'),'sha256')`, byte lengths and explicit column
selection. Fixed joins retain parent/course/user equality. Validate owner/course in the same
snapshot; recheck generation after commit while still holding the barrier. Stable JSON digest
includes every selected field, scope, target and limit. Never infer legacy provenance.

CLI opens a dedicated direct connection, prints JSON only after successful return, emits a fixed
safe failure without SQL/exception details otherwise. Preview carries `advisory_only: true` and
`execution_supported: false`; there is no cost estimate, provider invocation or import of jobs.

## Implementation plan

1. Record real dev/API/browser baseline; pause worker for synthetic DB tests.
2. Write/run failing tests for the cases above, then implement only this preview.
3. Verify focused/full/static checks, unchanged frontend/browser checks and actual restarted
   dev/API desktop/phone smoke. Do not reset/seed retained accounts or run paid/live calls.
4. Document operation/limitations/evidence, commit/push own branch and stacked draft PR against
   S51. Keep main unchanged. Actual staging/consented apply/cutover requires its own next spec.

## Acceptance / limits

Verified27 new cases;14 meaningful initial red checks (two other initial failures were fixture ID
collisions, corrected before acceptance). Full842 backend pass/1 optional local Storage skip,
102 frontend/6 browser checks and Ruff/format/pyright/web lint/types pass. Read-only enforcement,
source/deletion races, post stops and actual synthetic Gemini-target CLI are covered without any
provider call or retained-account reset. Real dev/API/browser before/after evidence is in the
handoff. This feature intentionally cannot re-embed or cut over data. Backfill
execution must separately revalidate all source/chunk/account/target evidence, enforce explicit
consent/spend bounds, preserve citation IDs and stops, stage vectors, atomically publish and support
rollback. Preview hashes/IDs are private account metadata: keep stdout in a protected local file
if saving it, never commit or paste it into a public issue.
