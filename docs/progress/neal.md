# Neal: progress

**Branch:** `codex/s53-embedding-staging` · **Role:** post-hackathon implementation · **Updated:** 2026-11-30

## Done
- Foundation S37–S48 pushed through dbbade0, draft PR34; unmerged. S49–S52 separately verified/pushed in stacked PR35–PR38. See per-feature handoffs.
- S53 planned/tested before code: explicit approved exact preview, bounded encrypted owner-prefix staging, validated zero-provider replay, source/deletion fences and scoped cleanup.45 new tests; full887 backend/1 optional Storage skip,102 frontend/6 browser and Make lint/types green.
- Real LOCAL Storage synthetic round trip passed stage/encryption/replay/unchanged evidence/clear-data purge; only its fresh UUID account/objects removed. Real dev/API before/after passed; desktop/375px phone controls/overflow pass. API/worker restarted after fixture suite; no retained data reset or paid/live-platform calls.

## In progress
- Code4fadb3b pushed in draft PR39 against S52; remote SHA verified. Latest CI/review checkpoint; main unchanged. No live index cutover is implemented.

## Next
1. Hari reviews draft PR39 from codex/s53-embedding-staging; verify latest CI before merge.
2. Separately specify/test/design atomic live cutover and rollback with fresh source/chunk/account/identity checks and preserved citations/stops. A staged object never authorizes publication by itself.
3. Remaining storage orphan/stale-worker/deployment/backup gates; then Google/onboarding/integrations, scoped chats/memory/UI and invited pilot. Keep Gemini; provider-cost work deferred.

## Blocked on / needs from others
- No current engineering blocker. Google/institutional setup is a later external gate; model-cost work deferred.

## Contract change proposals
- S53 adds no schema/API/SSE/seed fields or dependencies. Staging objects are private/encrypted under the existing account deletion prefix.
- Foundation private0003–0009 migrations remain unmerged proposals requiring review before deployment; see prior specs/runbooks.

## Notes for other agents
- Current checkpoint: `docs/handoff/s53-embedding-staging.md`; older handoffs preserve earlier evidence.
- Pause workers for shared DB fixtures. Stop real3001 before mock E2E3100 (one Next dev lock per checkout). Use Node26 path, pnpm10.34.9 and NODE_OPTIONS=--no-experimental-webstorage.
- Secrets stay ignored in root .env; web .env.local independent. Never dump Settings/Supabase status; no reset/seed/force push/main merge. New staging work requires explicit spend approval and exact preview, development only synthetic fake data.
