# S54 — Invited workspace access

**Status:** Implemented and verified — independent contract/diff reviews and root synthetic HTTP
acceptance passed; pending root-managed PR merge. User resumed the accepted priority plan2026-12-08.
**Owner:** backend/data; one author worktree. Phase1 identity foundation; setup state is S55.

## Spec / student behavior

Authentication still verifies the project JWT. Authorization separately restricts workspace use
to an operator-managed grant keyed by the existing Auth UUID. No email suffix, provider chooser,
profile field or editable user_metadata can admit a student or merge two workspaces.

Add WORKSPACE_ACCESS_POLICY=open|invited, default open for the existing development/mock demo.
Production requires invited; invited requires DATA_SOURCE=db even outside production. No invalid
configuration silently falls back to mock/open. All ordinary protected endpoints inherit eligibility
inside the existing guarded DB session before workspace side effects. Existing error envelope:
403 access_denied, plain message “This account isn't on the pilot list yet.” No credentials/SQL or
other identity details in responses. Missing/revoked grant denies; lookup failure is a safe503.
Keep401 identity failures unchanged. Health stays public. DELETE /me/data remains verified-identity
only, so denied/revoked users can clear saved data and retry pending cleanup.

Public private-URL ICS independently checks the resolved owner's grant inside the same barrier;
uninvited/revoked maps to the existing generic404 Calendar not found. No cached successful grant
lookup. Existing feed token/deletion rechecks stay. Previously delivered content/calendar caches
cannot be recalled; this feature never claims otherwise.

## Private contract / operator administration

Migration0010 creates public.workspace_access(user_id UUID primary key references auth.users(id)
on delete cascade, state text active|revoked, updated_at timestamptz not null default now()).
No backfill/automatic admission and no course data. RLS enabled, all client/PUBLIC grants revoked;
no client-write/read policy. Trusted backend/operator DB role only. Ordinary clear-saved-data keeps
this minimal grant bookkeeping; Auth removal cascades it. Do not change Auth IDs/profiles to grant.

A narrow CLI `app workspace-access --user-id UUID --action grant|revoke` validates args, uses
ignored DB config, confirms the Auth user exists and changes only that grant. It prints a fixed
safe result/error, never DSN/SQL/key/account content. If policy open, report explicitly that grants
are stored but not enforced in this environment. No enrollment HTTP/UI/email signup hook yet.
Grant management does not require normal workspace eligibility, since it is operator-only.
Open-mode grant management is stored-only and makes no drained-revocation guarantee.

In invited mode, revocation is a DRAIN operation, not an unimplemented promise of instant cancellation. All
invited-mode protected API/SSE/feed/worker operations hold a shared `workspace-access:{UUID}` session lock
through the existing user_work lifetime, acquired BEFORE the account-data shared barrier; grant
is checked on that session. Grant/revoke takes exclusive workspace lock nonblocking. If any guarded
work is active, admin returns busy/409 without changing state; operator deliberately retries after
drain. Successful revoke commits before unlock, so subsequently admitted API/source/index/Storage
work fails and no previously guarded operation remains active. No long SQL transaction across I/O.
Already opened local interactive login pages may finish their own lifecycle; completion cannot
publish after denial. Production hosted browsers remain disabled. Direct trusted SQL administrators
are outside this application guard, as with existing repository access.

Use a dedicated fresh idle autocommit connection with no pre-existing advisory locks for admin
operations; reject a reentrant caller rather than upgrading its own shared lock. Close the session on ambiguous/canceled
lock acquisition/release, preserve original errors and never leak a lock. Lock order is workspace →
account → existing source/parent/intent hierarchy; admin never waits for account locks while holding
the grant row. Privacy cleanup remains account-only and must never depend on a grant.

## Test cases (red before code)

| ID | Acceptance |
|---|---|
| S54-T01 | Production rejects open; invited+mock invalid; explicit dev open/demo remains compatible |
| S54-T02 | Missing/revoked valid-JWT user denied normal APIs before profile/chat/provider/connector/queue writes; active exact UUID allowed |
| S54-T03 | Google/email sessions obey same grant; forged email/profile/user metadata cannot self-admit or change another owner |
| S54-T04 | Public ICS denies uninvited/revoked owner indistinguishably from unknown token; rotation/deletion checks remain |
| S54-T05 | Auth-only privacy deletion/retry works while denied; grant remains through clear-data; Auth delete cascades grant |
| S54-T06 | Workers, scheduler and processing admission use the same guard; denied owner cannot fetch/publish and does not stop other owners |
| S54-T07 | Real second-connection active API/SSE/worker guard makes admin busy with unchanged state; drained revoke succeeds and later work denies |
| S54-T08 | Failure/cancellation releases/closes locks, no nested pool lease; transient policy lookup is safe503, not open access |
| S54-T09 | Private table denies authenticated/anon access; owner separation; no inferred/backfilled grants or public model/schema leak |
| S54-T10 | CLI fixed output/errors/valid args, missing owner; preserves Auth IDs/data; documented direct/session DB pooling |

Denied task delivery must fail before credentials/processing claim and never enter the source-auth
or processor-failure classifier. It is a non-retrying queue failure (existing framework policy),
not a source connection/auth failure. Intent/source rows remain unchanged and existing durable
pending work is left for normal recovery after readmission; admission changes never reset retry
budgets/stops. Scheduler/dispatch/recovery per-owner loops skip AppError and continue other users.
Privacy deletion retry scheduling is independent of eligibility.

## Design plan

Implement a small private db.workspace_access module: safe denied/unavailable errors, optional
shared gate, operator mutation and exclusive nonblocking gate. Lazy-import it into user_work to
avoid the existing deletion→processing import cycle. Keep all existing account generation/lease
logic. This single established guard reaches API data_user, feeds, source/processing/recovery work
and login completion rather than adding a second pool lease per request. Map only eligibility denial
to generic404 in ICS; do not swallow unrelated cleanup/config failures as success.

CLI uses direct config/DB session with5s connection/statement timeouts and no secret logging.
Settings adds the policy with startup validation; tests force open explicitly unless exercising
invited mode. Do not make a live OAuth call or auto-enroll any retained account.

## Implementation plan

1. Root restores existing local stack without reset and verifies full baseline/before API/dev UI.
2. Independent review of this spec/contract/lock order, mark Ready, commit initial spec checkpoint.
3. Author uses its own branch/worktree, writes/runs failing synthetic/unit/DB cases, then implements
   smallest passing code. Apply additive0010 locally without resetting imports; register migration.
4. Coordinator independently reviews actual diff; reproduce/fix concrete regressions. Full tests,
   lint/types/build/browser as relevant; restart/check real API/dev after acceptance; worker paused
   throughout shared DB suites. No paid model/live LMS call.
5. Author commits/pushes evidence/docs; root reviews green PR/main CI and merges only after checks.
   S55 setup persistence and later Google callback UX are separate following features.

## Acceptance / rollout limits

29 new synthetic cases; full916 backend passed/1 optional Storage skip. Ruff/format/pyright and
exact public OpenAPI parity passed. Root verified actual HTTP401/403/no-profile, grant/me/feed200
and revoke/me403/feed404 with a fresh temporary UUID; its Auth data and server were removed.
Unchanged frontend102 unit/6 browser/build/static checks passed. See
[handoff](../handoff/s54-workspace-access.md) and [runbook](../deployment/workspace-access.md).

This is application workspace admission, not institutional enrollment proof, Google
provider configuration, hosted-browser login, durable billing quotas, or public-student launch.
Drain all API/worker versions before enabling invited mode; an old process/open mode/direct SQL
writer is not fenced by new code. Apply0010 first, provision reviewed UUID grants using trusted
admin access, then enable invited consistently on API/worker; never fall back to open on rollback.
Use direct/session pooling; transaction pooling is incompatible with session advisory locks.
