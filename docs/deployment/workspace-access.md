# Invited workspace access (S54)

This backend feature separates a verified Auth identity from permission to use the pilot.
It is not Google provider configuration, institutional enrollment proof, or a public launch.
See [S54](../specs/S54-workspace-access.md) for the reviewed contract and tests.

## Configuration and rollout

`WORKSPACE_ACCESS_POLICY=open` preserves the local development/mock demo. Production refuses
open mode. `invited` requires `DATA_SOURCE=db` in every environment; invalid configuration never
falls back to open or mock. Apply additive `0010_workspace_access.sql` before enabling invited
mode. There is no backfill or automatic grant for existing users. Existing imports/Auth UUIDs
are retained. Do not reset or seed an existing account.

Drain every old API and worker version, apply ordered migrations, provision reviewed existing
Auth UUID grants with a trusted operator DB role, and enable invited consistently across API and
workers. A mixed fleet containing old/open code is not fenced by this change. Use direct or
session-pooled PostgreSQL; transaction pooling cannot maintain session advisory locks.

## Operator command

From `backend`, replace `EXISTING_AUTH_UUID` with the reviewed user's existing Auth UUID:

```text
uv run app workspace-access --user-id EXISTING_AUTH_UUID --action grant
uv run app workspace-access --user-id EXISTING_AUTH_UUID --action revoke
```

The command uses ignored database configuration, a dedicated idle autocommit connection and
5-second connection/statement limits. It creates no Auth user, checks no email suffix and changes
only the private grant record. RLS and revoked client privileges prevent authenticated/anonymous
browser access. Operator database privileges are required; this is not a student API.

In invited mode, protected operations hold a shared workspace lock before the existing account
barrier for their entire lifetime, including streamed chat and processing. Grant/revoke uses a
nonblocking exclusive workspace lock. Busy work causes a conflict without changing the grant;
retry deliberately after it drains. A successful revoke commits before releasing the lock, so
subsequent guarded work is denied. It does not cancel an already admitted remote request.
Reentrant admin calls or connections already holding advisory locks are refused.

In open mode, the command explicitly reports **stored but not enforced**. It makes no drained
revocation guarantee there. Never roll a failed invited deployment back to open for convenience.
Restore a compatible invited-mode build and resolve its configuration/migration issue instead.

## API, jobs and privacy

Missing/revoked grants return the existing error envelope with HTTP403, `access_denied`, and
“This account isn't on the pilot list yet.” Identity failures remain401; lookup failure is a
safe retryable503. Public private-link feeds return the same404 as an unknown calendar for an
ineligible owner. Unrelated lookup/deletion failures are not disguised as successful access.
No public request/response/SSE schema changed. Health remains public.

Denied worker delivery fails before credentials, processing claims or source-failure
classification. It does not expire platform credentials, mutate connection health, consume an
intent attempt or reset a stop. Per-owner scheduler/dispatch/recovery loops skip denial and
continue other users. Existing durable pending work can be recovered after readmission.

`DELETE /me/data` remains verified-identity-only and can resume pending cleanup even when the
workspace grant is absent/revoked. Saved-data clear removes imported content/files/jobs but keeps
minimal workspace grant bookkeeping; deleting the Auth account cascades the grant. Cleanup's
account-only lock path never requires eligibility. Delivered content and external calendar caches
cannot be recalled; this feature does not change retention or backup obligations.

## Verification and handoff

Synthetic fixtures exercise denied/allowed/forged identities, public feed privacy, data clear,
RLS, nonblocking drain through SSE/nested work, worker pre-claim denial, failure/cancellation and
fixed operator output. No retained user was enrolled and no live model/platform call was made.
Exact local counts, root HTTP proof and commit are recorded in the
[S54 handoff](../handoff/s54-workspace-access.md). Google callback UX/setup persistence are later
features; no UI deployment or institutional sign-in success is implied.
