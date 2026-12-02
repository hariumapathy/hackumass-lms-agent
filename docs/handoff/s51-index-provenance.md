# S51 checkpoint — 2026-11-28

Branch `codex/s51-index-provenance`, based on S50 `1659ac5` (PR36, both CI jobs passed).
Code `f3d3d0b` is pushed in [draft PR37](https://github.com/hariumapathy/hackumass-lms-agent/pull/37); backend and web CI passed at that commit.
Stack review against `codex/s50-embedding-contract`; do not merge main. Prior layers are PR35
(download grants) and PR34 (foundation). User requires one feature per branch and planned TDD
with actual dev-server checks before/after.

S51 is implemented/verified: nullable private chunk fingerprint with no default/backfill; new
processor/seed vectors get only their captured actual stable identity. Query vector+fingerprint
travel together and vector candidates require equality before limits; lexical evidence remains
available across spaces. Identical content with NULL/mixed/wrong fingerprints stops safely with
no embedding/upload/relabeling. Historical citations and existing chunk IDs remain available.

Evidence:16 initial red cases and two further unchanged-read races reproduced before their fix;
21 new cases total. Full815 backend pass/1 optional Storage skip,102 frontend/6 browser and
Ruff/format/pyright/web lint/types green. Seed fixtures use new synthetic users/unique namespaces,
not retained demo accounts. Existing vector-only/crowding fixtures now explicitly select matching
spaces; ordinary raw rows stay NULL. Root independently reviewed the implementation/race fix.
Public OpenAPI excludes embedding_fingerprint; no public DTO/SSE change.

0009 applied/registered locally, no data reset or automatic backfill. Baseline dev/API200 and real
sign-in browser passed; after reload desktop/375px phone controls+overflow, API health200 and
unauthenticated account401 passed. Worker paused through fixtures and restarted afterward.
Real dev3001, production demo3000 and API8000 remain available. Screenshots are local untracked
`/tmp/hackumass-s51-{before,after-desktop,after-phone}.png`. Full suite evidence `/tmp/s51-backend-tests.log`.
No paid-model/live-platform verification claimed. Keep runtime secrets ignored/separate.

Next:
1. Review S51 PR37 with the preceding stacked layers; keep main unchanged.
2. S52: separately design consented staged backfill/cutover, preserving source snapshots,
   current evidence/citation IDs, budgets/stops and rollback. Never guess old identity or silently
   send all private legacy text to a provider. Legacy semantic coverage stays intentionally absent;
   lexical evidence remains usable. This feature alone does not close every RS07 gate.
3. Remaining object orphan/stale-worker/deployment/backup gates, then Google/integrations,
   course chats/memory/UI/pilot. Keep Gemini; provider-cost work is deferred.

See [S51 spec](../specs/S51-index-provenance.md) and [rollout/limits](../deployment/index-provenance.md).
