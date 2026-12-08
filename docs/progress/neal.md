# Neal: progress

**Branch:** `codex/s54-workspace-access` · **Role:** planning coordinator · **Updated:** 2026-12-08

## Done
- Planning PR33 and implementation PR34–PR39/S37–S53 merged main on2026-12-02 by explicit user authorization. Existing feature handoffs preserve historical evidence.
- S53 planned/tested before code: explicit approved exact preview, bounded encrypted owner-prefix staging, validated zero-provider replay, source/deletion fences and scoped cleanup.45 new tests; full887 backend/1 optional Storage skip,102 frontend/6 browser and Make lint/types green.
- Real LOCAL Storage synthetic round trip passed stage/encryption/replay/unchanged evidence/clear-data purge; only its fresh UUID account/objects removed. Real dev/API before/after passed; desktop/375px phone controls/overflow pass. API/worker restarted after fixture suite; no retained data reset or paid/live-platform calls.

## In progress
- Dec8 re-audit listed to user; continuation authorizes the reviewed plan. PR42 merged; S54 invited workspace access spec/contract drafted before code. One backend/data author, separate worktree; root reviews. Local stack restored without reset; fresh baseline underway.

## Next
1. Review S54 contract/lock semantics, mark Ready, red tests then implementation. Require API/feed/worker admission, auth-only privacy cleanup and drained revocation.
2. Verify focused/full/static/before-after dev, commit/push/review/merge. S55 persistent setup then Google callback UX, not a whole-plan batch.
3. Preserve imports, keep Gemini, no live provider/canvas calls or auto-grants; user expects continued work with professional checkpoints before usage ends.

## Blocked on / needs from others
- Fresh local stack/baseline check underway; Google live configuration remains a later external gate. Live sign-in/subscription verification will need Google/Supabase configuration, HTTPS staging and consenting tester; no secrets requested in chat.

## Contract change proposals
- S54 reviewed private0010 workspace_access table (AuthUUID/state/time, RLS/no client access); grants survive saved-data clear, Auth delete cascades. Policy/startup/error behavior and drain semantics in Ready spec. Root/two boundary reviewers agree before code.
- S53 adds no schema/API/SSE/seed fields or dependencies. Staging objects are private/encrypted under the existing account deletion prefix.
- Private0003–0009 migrations now merged; actual hosting rollout/drain/migration/rollback verification remains a deployment gate.

## Notes for other agents
- Current checkpoint: `docs/handoff/s53-embedding-staging.md`; older handoffs preserve earlier evidence.
- Pause workers for shared DB fixtures. Stop real3001 before mock E2E3100 (one Next dev lock per checkout). Use Node26 path, pnpm10.34.9 and NODE_OPTIONS=--no-experimental-webstorage.
- Secrets stay ignored in root .env; web .env.local independent. Never dump Settings/Supabase status; no reset/seed/force push. Completed-work main merge/old-branch cleanup explicitly authorized2026-12-02. New staging work requires explicit spend approval and exact preview, development only synthetic fake data.
