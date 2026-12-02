# S49 — Bind external downloads to observed connection grants

**Status:** Done — merged to `main` on 2026-12-02 via [PR35](https://github.com/hariumapathy/hackumass-lms-agent/pull/35). Deployment/remaining gates: [launch readiness](../deployment/launch-readiness.md).

**Implementation checkpoint (historical):** Implemented and verified on `codex/s49-download-grants`, based on `dbbade0`; unmerged. Spec/design and red tests preceded implementation.

## Spec and test cases

Persist the owner/platform connection ID and secret revision when a source observation captures
a material download reference. A worker cannot adopt whatever credential exists at execution,
use an old reference with a replacement credential, or fall back to an unsigned request when
credentials are missing. Legacy references without recorded grants require a trusted refresh.
Cached inline text/transcripts/posts remain independent of a live platform connection.

| ID | Expected behavior |
|---|---|
| S49-T01 | Capture binds download grant; fresh observation may rebind pending work, while routine replay cannot adopt replacement credentials |
| S49-T02 | Missing/disconnected/replaced/ABA grants cause zero HTTP requests and no new result publication; inline cached processing still works |
| S49-T03 | Each redirect rechecks the grant; credentials stay only on the configured Canvas origin and never reappear after a cross-origin redirect |
| S49-T04 | A disconnect/replacement during an in-flight response may let that request finish, but cannot start a redirect or publish downloaded results afterward |
| S49-T05 | Source/intent changes during worker setup are fenced; no secret/source response in errors, stop states remain bounded and owner-scoped |
| S49-T06 | Before/after real local server smoke and full synthetic/static checks pass; old paths/public contracts unchanged |

## Design plan

Add paired nullable internal grant UUIDs to processing_intents (migration0008). NULL is valid for
cached material/post work; a download with NULL grant is unavailable until freshly observed.
Capture receives the already-validated grant inside the existing S46 source transaction.
Stopped configuration/permanent/exhausted work retains its old binding; recover it through the
approved operator/source-change trigger, then a fresh observation. Routine sync does not reopen
the stop or silently adopt replacement credentials. This deliberate two-step recovery preserves S45.

Extend the typed S48 binding
with platform/grant metadata, and validate connection→secret→parent→intent before credential
read and before publication. Credential ciphertext and grant are loaded in one query; compare
against the recorded binding before decrypting. No row locks span external calls.

Production HTTP downloads require that validated binding. Manually follow bounded GET redirects
with a pre-request checkpoint per hop, preserve byte limits/status classification, and drop
Authorization across origins permanently for that chain. Only the configured Canvas origin may
receive a bearer credential; signed external file URLs still require a valid recorded grant but
receive no bearer. An already-sent request cannot be recalled; check again at completion and
publication. Unsupported authenticated download platforms fail closed until a reviewed transport
exists. Trusted fake downloader helpers remain available for offline processor tests.

## Implementation plan

1. Start/check baseline local web/API; keep worker paused during shared-DB tests. Write and run
   failing capture/worker/redirect/disconnect tests with synthetic users and mocked HTTP only.
2. Apply additive0008; implement captured grant binding, guarded worker setup/publication and
   checkpointed bounded redirects. Preserve S45 retry stops and S48 origin fences.
3. Run focused/full backend, frontend/static checks and independent feature review. Start/reload
   the dev services and verify the actual app before/after; record limits without claiming live
   account verification. Commit/push this feature branch and open a stacked PR against the
   unmerged foundation branch; never merge main as part of this workflow.

## Limits / acceptance

S49-T01–T06 verified with22 new synthetic cases. Final770 backend pass/1 optional Storage skip,
102 frontend tests and6 browser tests pass; backend/web lint/types/format green. Independent
feature review found no safety/locking blocker; stopped-work two-step recovery is explicit.
Baseline production web/API and actual dev browser returned200 before implementation; after
reload the dev sign-in screen passes desktop/375px phone checks without horizontal overflow.
An ephemeral synthetic authenticated user/course passed ownership through the real API and was
cleaned up. No live Canvas account or paid-provider request was used as feature evidence.

This is credential/epoch safety, not complete download SSRF/DNS rebinding or private-IP
policy, object orphan cleanup, embedding provenance or hosted-login implementation. Those remain
separate stages/features. No live platforms or paid models in automated tests.
