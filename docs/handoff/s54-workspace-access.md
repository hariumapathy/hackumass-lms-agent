# S54 workspace admission handoff

**Author branch/worktree:** `codex/s54-workspace-access`, isolated `hackumass-lms-agent-worktrees/s54`.
**Spec checkpoint:** `559530b`. User authorized reviewed continuation and root-managed merges.

## Implemented

- Private additive0010 Auth UUID grants, RLS/no browser privileges, no backfill.
- Open development compatibility; production requires invited and invited requires DB mode.
- Workspace admission before account barriers, retaining source/index/deletion fences.
- Exact-user API/feed/worker denial, uncached checks, safe503 failures, account-only privacy clear.
- Fresh-session operator grant/revoke, nonblocking drained changes and fixed sanitized output.
- Cancellation/response-loss closure and original-error preservation; no extra pool lease.

## Evidence

Tests preceded implementation:16 initial failures in `/tmp/s54-initial-red.log`,3 additional
worker/lookup failures in `/tmp/s54-admission-red.log`,2 close-failure regressions in
`/tmp/s54-close-red.log`; one later admission-lock SQL failure reproduced red in
`/tmp/s54-lock-failure-red.log`.29 new cases passed in `/tmp/s54-focused-final.log`.
Ruff, format, pyright and `git diff --check` pass; generated OpenAPI exactly matches the committed
public contract. Final full backend:916 passed/1 optional Storage skip in
`/tmp/s54-full-final.log` (23.75s). Final unit14 passed in `/tmp/s54-unit-final.log`.

Root's actual HTTP8001 synthetic acceptance passed: anonymous401, uninvited403/no profile,
grant/me200/feed200, revoke/me403/existing-feed404. The temporary Auth UUID cascaded cleanup and
child server stopped. A harness-only `profiles.id` typo was corrected to `user_id`; no app fault.
Root's unchanged frontend102 unit/6 browser/build/static acceptance passed. No real Google/LMS
or paid-provider verification is claimed. Commit/PR identity is the pushed branch/PR checkpoint;
the coordinator owns the final main merge and main CI.

Only0010 was applied/registered in local migration history; no reset/seed, real user grants,
live provider/LMS calls or ignored configuration copies. Worker remained stopped during fixtures.
Root owns unchanged frontend/build/browser acceptance and actual dev/API before/after checks.

## Operations / next person

Read [runbook](../deployment/workspace-access.md) before enabling invited. Drain old/open API and
worker processes, provision reviewed existing UUID grants and use direct/session pooling. Busy
admin calls leave state unchanged. Privacy cleanup and its retry scheduler remain independent.
Do not grant by email metadata, reopen policy on failure, reset stopped intents or change Auth IDs.

Google provider/callback configuration and persistent setup are not implemented by S54. Wait for
the root-managed green PR/merge and a separately Ready next spec before subsequent feature work.
No main merge or service restart is performed by the author.
