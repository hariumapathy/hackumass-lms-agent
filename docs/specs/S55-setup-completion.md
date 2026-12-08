# S55 — Persistent setup completion foundation

**Status:** Ready — coordinator and independent identity/data peer contract review2026-12-08. **Phase:** student experience1.
**Dependency:** S54 workspace eligibility. **Owner:** Neal/coordinator + delegated backend author.

## Student task and scope

Remember whether this student finished the current setup across devices, independently of connected
platform count. Existing real workspaces retain access to their work. This spec is the server
foundation only; S56 consumes it for callback/finish UX. It does not implement platform/course
preferences, capability discovery, calendar confirmation or Google provider configuration.

## Contract and acceptance criteria

- `GET /me/setup` returns `{current_version:1, completed_version:0|1, completed:boolean,
  account_generation:integer}`. Missing state is virtual incomplete; GET creates no profile/state.
  Completed is derived from persisted completed_version against the fixed current version1.
- `POST /me/setup/complete` accepts ONLY `{setup_version:1, account_generation:nonnegative integer}`.
  Strict integers: reject booleans/coercion/extra fields, especially supplied owner IDs. Response is
  the GET shape. Wrong schema version is422; mismatched current account generation is409/conflict
  with a plain-language retry message. Missing/invalid Auth remains401; S54 missing/revoked grant403.
- Both endpoints use `data_user` and its request-bound connection: workspace then account barrier.
  Re-read S40 `generation()` through this same bound connection before the write and compare the
  submitted epoch; no separate unlocked epoch lookup or nested lease. Pending cleanup stays503.
  A pending mark after admission/check is safe because cleanup drains the shared barrier then
  deletes the resulting row. A pre-clear completion must never recreate completion after clear.
- Completion needs no platform, Canvas credential, imported classes, profile or paid service.
  It is owner-bound and monotonic/idempotent. Duplicate/concurrent POSTs preserve the first
  completed_at/reason. Never change Auth IDs, grants, source state, queue or import data.
- New private table `public.setup_state`: user_id UUID PK references auth.users(id) ON DELETE
  CASCADE; completed_version integer NOT NULL CHECK(completed_version=1); completed_at timestamptz
  NOT NULL DEFAULT now(); completion_reason text NOT NULL CHECK IN ('student','legacy').
  RLS enabled, revoke all from PUBLIC/anon/authenticated, no browser policies or grants.
- Additive0011 migration snapshots existing actual user-data owners ONCE from the explicit
  existing `profiles.USER_TABLES` owner union (review all names, do not dynamically enumerate
  future tables). Insert completed_version1/reasonlegacy, ON CONFLICT DO NOTHING. Exclude bare
  auth.users, workspace_access, account_data_state and processing bookkeeping. Join Auth ownership
  as required. Preserve all existing IDs/imports/chats; do not reset/seed. New profiles/connections
  created after migration never imply completion. A previously cleared Auth-only account starts
  incomplete. Legacy reason stays private and distinct from student-confirmed completion.
- Clear-data deletes setup_state in existing relational cleanup transaction. Keep workspace grant
  and S40 account-generation bookkeeping. Auth deletion cascades setup state.
- Mock mode is the static-semester exception: every untouched authenticated mock owner reads
  virtual completed_version1/generation0 without insertion. Store only per-owner overrides in
  app.state. Mock DELETE /me/data sets that owner incomplete at previous generation+1; stale
  POST409, fresh POST completes at the same generation. Other owners stay unchanged. Restart
  restores the static demo baseline; this exception NEVER resets real DB generations or enables
  production fallback. GET/POST shapes and strict validation are identical to DB mode.
- OpenAPI/Pydantic/generated TypeScript/client method and MSW fixtures change together; existing
  Me/SSE contracts stay unchanged. UI routing/finishing behavior deliberately remains unchanged
  in this backend-foundation feature. Do not claim the real Google flow works.

## Design

Store only completion, not a wizard step machine. Version1 is a fixed product contract; future
version changes require their own reviewed spec/migration. Generation is S40's durable privacy
counter, not a new independently reset revision. No reset endpoint or implicit read backfill.
Use a tiny repository plus account routes and the existing owner/deletion guards. `INSERT ...
ON CONFLICT DO NOTHING` makes repeated completion stable. GET/POST responses are derived from
current guarded owner state. Database outages fail safely using the existing error policy.

## Implementation plan

1. Review schema/API/mock contract with coordinator and a separate reviewer; mark Ready and commit
   spec before tests. Own branch/worktree off reviewed S54 main, no competing shared-file writer.
2. Write numbered tests below; run against old code to record real404/missing table/state failures.
3. Implement0011, repository, guarded routes, strict schemas, clear-data integration and mock policy.
4. Generate OpenAPI/TS and add typed client methods/MSW fixtures without changing student flow.
5. Focused/full backend, frontend unit, lint/format/type/parity, relevant browser/build checks;
   use local DB synthetic users only, worker paused. Apply/register ONLY0011; never reset/seed.
6. Root independent diff/lifecycle review and actual HTTP before/after synthetic check; update
   docs/spec/index/progress/devlog/pitch where warranted, commit/push PR, green CI then root merge.

## Numbered tests (tests first)

- S55-T01 absent GET virtual incomplete, generation0, zero profile/setup writes; existing Me unchanged.
- S55-T02 strict version/generation validation including bool/string/negative/unsupported/foreign
  fields; unauthorized401 and revoked/uninvited403 before any completion write.
- S55-T03 completion without sources/profile, repeated GET across clients persists; other owner
  remains incomplete and cannot choose/request foreign owner.
- S55-T04 repeated and simultaneous completion leaves one row, unchanged completed_at/reason;
  legacy completion stays legacy.
- S55-T05 clear removes completion; new GET incomplete at advanced generation; stale pre-clear
  POST409 even after a new profile/connection, fresh completion succeeds.
- S55-T06 pending cleanup rejects GET/POST; admitted completion and clear serialize/drain correctly,
  with no completion surviving a completed clear. Synthetic FakeStorage only.
- S55-T07 migration-once snapshot of preexisting profile/import/chat owners is completed legacy;
  Auth-only/cleared users excluded, later rows do not trigger heuristic; data/IDs unchanged.
- S55-T08 table RLS/privileges deny anon/authenticated direct access; Auth delete cascades.
- S55-T09 exact mock/client/MSW/OpenAPI/type parity, unchanged existing endpoints/SSE, no platform/
  provider/Storage/source job calls in completion. Mock two-owner reset/stale/restart behavior
  follows the explicit static-demo exception. No Google/manual launch claim.

## Rollout, rollback and limitations

Deploy ordered0011 before setup readers/writers. Drain older processes for the one-time legacy
snapshot: do not let an old onboarding flow finish invisibly while the snapshot is applied.
S56 rollout must address older browser tabs and finish routing explicitly. Migration preserves
legacy data; missing/new state is incomplete, never inferred complete from a connection count.
Disable setup-dependent UI or restore a compatible build on failure; retain additive table and
imports instead of destructive down migration. Do not lower versions or restore erased state.
Actual Google/Supabase/provider allowlists, hosted HTTPS and consenting tester remain external gates.
