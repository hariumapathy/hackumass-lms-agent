# S53 checkpoint — 2026-11-30

Branch `codex/s53-embedding-staging`, based on S52 `6ac1972` (draft PR38); target that branch
for stacked review. Code `4fadb3b` is pushed in [draft PR39](https://github.com/hariumapathy/hackumass-lms-agent/pull/39);
remote code SHA verified. Earlier layers PR34 foundation, PR35 S49, PR36 S50, PR37 S51 remain unmerged.
Fresh origin/main was already included, still be13793. User requests one feature/branch, workflow
and push for Hari. Keep main unchanged; no force push or retained-account reset/seed.

## Implemented

Explicit approved exact fresh S52 preview, owner/course/target/input bounds; coherent read-only
text/hash capture; shared account barrier and nonblocking per-plan lock; validated/copy-isolated
batches and encrypted private Storage stage; exact authenticated replay without provider calls.
Staging never alters live chunks/citations/fingerprints/current flags/intent stops. No migrations,
dependencies, public API/SSE/seed changes. New operator command only; Gemini retained.

Eight review red failures fixed after the original22 red cases: production fake override, identity
mutation during awaited refresh, earlier mutable vector batch, known/semantic duplicate cleanup,
302/307 success and injected redirect following. Storage now requires2xx, never follows staging
redirects, streams32MiB cap before decryption and preserves objects on definite duplicates.
Independent auth/deletion peer rereview found no further concrete current-feature blocker.

## Verification

- `make setup`, baseline842 backend/1 optional skip +102 frontend passed.
- Final `make test`:887 backend passed/1 optional local Storage skip;102 frontend passed.
- Final `make lint`: Ruff/format/pyright/web lint/types passed;6 mock browser E2E passed.
-45 new S53 cases;22 initial red and8 additional reproduced review failures before fixes.
- Actual LOCAL SupabaseStorage with a fresh synthetic account, fake embeddings and ephemeral Fernet
  independently passed encrypted stage, zero-provider replay, unchanged preview and clear-data
  purge. Only its temporary UUID account/objects were removed. No imported accounts reset and no
  paid model/real LMS call. Runtime service key captured in memory, never printed or committed.
- Public OpenAPI excludes staging/private fingerprint. Actual dev/API baseline passed; after API
  restart desktop/375px phone sign-in controls/overflow passed, health200/unauthenticated /me401.
  Worker paused through fixtures, restarted after acceptance. Dev3001/demo3000/API8000 available.

Local evidence `/tmp/hackumass-s53-{baseline,final-tests,final-static,e2e}.log`,
`/tmp/s53-{unit-red,db-red,review-red,conflict-red,semantic-conflict-red,upload-redirect-red,injected-redirect-red}.log`.
Screenshots `/tmp/hackumass-s53-{before,after-desktop,after-phone}.png`.
Do not treat local logs as shared CI: GitHub runs backend non-integration + frontend static/unit;
full local DB/browser/Storage proof above is separate. Reproduce feature tests from backend with
`uv run pytest tests/test_s53_staging_cli.py tests/test_s53_transport.py tests/integration/test_s53_staging_db.py`.

## Limits / next

1. Hari reviews draft PR39 against S52. Check backend/web CI on the latest head before any merge;
   local acceptance above is complete. Keep the stacked dependency layers and main unchanged.
2. Separately specify/test/design atomic live cutover and rollback. Stage availability/approval
   never authorizes future publication; revalidate source/chunk/account/identity, preserve citations,
   current data and stops. S53 is not RS07 completion or student-launch readiness.
3. Remaining storage orphans/stale-worker/deployment/backup gates, then onboarding/integrations,
   scoped chats/memory/UI/pilot. Keep Gemini; provider-cost work remains deferred.

175s external-work +5s cleanup budget excludes separately bounded connection/DB setup/release.
Ambiguous failed uploads can leave unconfirmed objects; exact fresh replay can validate a complete
one later. General orphan reconciliation remains separate. Never rotate an existing encryption
key to repair a failed stage; diagnose configuration privately. See [runbook](../deployment/embedding-staging.md).
Pause workers for shared DB fixtures; one Next dev lock per checkout (stop3001 before E2E3100).
Use Node26 path, pnpm10.34.9 and NODE_OPTIONS=--no-experimental-webstorage. Keep root .env ignored
and web .env.local independent. Never print Settings, secrets or raw Supabase CLI status.
