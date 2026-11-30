# Local demo: live-test findings

Verified on Neal's laptop, 2026-11-14. Fixes are on main in `4d64086`; relay verification in `893eb0d`. No tokens, keys, or private course text belong in this report.

## Fixed and verified

| Issue | What happened | Resolution / evidence |
|---|---|---|
| Live login never opened on Windows | `POST /connections/{piazza,gradescope}/login` → 503: Playwright can't start a browser on the API's selector loop (NotImplementedError); bundled chrome.exe then failed with 'spawn UNKNOWN' | Playwright on its own Proactor-loop thread; visible window uses installed Edge/Chrome on Windows; `make setup` installs Chromium; live Piazza login + import + chat citation verified (Hari, 2026-11-15) |
| Demo API served stale code on Windows | `uvicorn --reload` reload hung / orphaned worker kept :8000 | `make demo-api` runs `uv run app serve` (no reload) |
| Removed posts read ': status changed' on Today | Change summaries only knew field names | 'X was removed' / 'X is back' (`app/core/change_text.py`) |
| Wrong Canvas host | Token validation hit `umass.instructure.com` and returned 404 | Corrected to official `umamherst.instructure.com` in defaults, guide, examples and specs; live token accepted |
| Dashboard ignored real data | Today/courses/items/changes/citations returned the mock semester even in DB mode | User-scoped DB routes; live account showed eight courses and 125 canonical deadlines; syllabus/announcement citations verified |
| Disconnect was a no-op | API returned success while keeping the connection and secret | Connection/secret removal and queued platform-job cancellation; isolation/idempotency integration test passes |
| Views stayed stale after imports | UI invalidated when work was queued, but did not watch for completion | Status monitoring invalidates cached views; live manual Refresh changed Today from updating to fresh without reloading |
| Merge waited behind bulk files | First import had courses/materials but no canonical deadlines until file jobs ran | Merge uses manual priority, ahead of bulk processing; queue-priority regression passes |
| Onboarding could declare readiness before merge | Platform fetch finished before canonical deadlines existed | Status includes queued/running merge jobs; readiness regression passes |
| Unreadable credentials left runs stuck | Decryption failed before run status was finalized | Run and connection become needs-reconnect; failing-first regression now passes |
| Slow first tab visits | Next dev compiled each route on first visit | `make demo-web` builds/starts production; real navigation and production build verified |
| Broken Google sign-in option | Local provider was not configured | Local demo hides Google; explicit opt-in for environments with a configured provider; email-link login verified |
| Local sign-in used stale runtime config | Existing local Supabase ignored the corrected callback allowlist; old API settings did not match | Restarted Supabase without resetting data and API via demo launcher; email sign-in works |

## Open issues / follow-ups

These were identified while inspecting the live rehearsal's screens and backing code. Destructive actions were not exercised against the live student's account.

| Priority | Issue | Evidence and next action |
|---|---|---|
| P1 | Delete my data leaves stored files and queued jobs | `backend/app/api/routes/account.py` deletes DB rows only; Storage/job cleanup is explicitly pending and S20-T07 is expected-failing. Complete cleanup before treating privacy deletion as finished |
| Implemented on review branch (S39) | Account switching reused cached views in synthetic two-user regression | Browser QueryClient is shared; query keys such as `me`/`courses` omit user ID and `auth-provider.tsx` does not clear the cache on sign-out/account changes. Add a two-user regression, cancel in-flight queries and clear/scope caches. S39 reproduced the browser-state issue with synthetic A/B accounts and now replaces account caches, resets local state and fences REST/SSE/late auth callbacks. Nine new regressions pass. This is not a cross-user DB authorization leak; changes remain unmerged for review |
| ~~P2~~ fixed (S25) | Calendar UI offers sample-data subscriptions for live accounts | Visible Settings/onboarding links contain `demo-token`; `calendar.py` builds the feed from mock items. Complete S25 or hide the controls for the live demo |
| ~~P2~~ fixed (S25, live-verified 2026-11-14) | Study-session approval is not persisted | `study.py` decision endpoint changes copies of mock blocks only. Complete S25 before claiming Add/Skip saves real study sessions |
| ~~P2~~ fixed 2026-11-14 (Echo360 hidden in Settings, onboarding and the sources bar) | Echo360 Connect is shown despite missing backend support | Live onboarding/Settings show it; `LoginManager` only registers Gradescope and returns 422 for Echo360. Hide/label unavailable while S15 remains stretch |
| P2 | Already-open tabs can retain the previous UI after a rebuild | This follow-up saw the old Canvas settings link until page reload; the fresh page had the corrected link. Reload rehearsal tabs after restarting/rebuilding; consider a deployment/version refresh notice |

## Demo verification and limits

- Real Canvas connection, import, Today, course details, Gemini answers, and syllabus-page/announcement citation cards were verified. A replacement token supplied afterward was accepted through Reconnect Canvas; its import completed and Today showed a fresh timestamp.
- Base run: 440 backend tests passed, 1 skipped, 1 expected failure; 71 frontend tests and six browser tests passed; lint, formatting, types and production build passed.
- Canvas updates are periodic (about 20 minutes) plus manual Refresh, not a Canvas Live Events feed. Search currently uses fake embeddings with keyword retrieval in the local demo; Gemini chat is real.
- Gradescope/Duo login is still a manual verification task, not a demonstrated failure. Echo360 is unimplemented stretch work.
- Hosted Supabase secret is unnecessary for this run: API, worker, Auth and Storage target the local Docker stack; its local keys are obtained by the demo launcher.


## Post-hackathon deletion regressions — review branch, 2026-11-24

Synthetic local accounts reproduced clear-data returning success while leaving files, ignoring Storage failure, replaying a deleted sync and stale merge, duplicate browser starts after a delayed generation lookup, and stale writes after lock loss/child-task request exit. S40 now covers these with durable retry, user work barriers, generation checks and guarded DB leases. Settings still offers deletion when loading is blocked. Backend588 pass/1 optional skip; the optional actual local Storage round-trip passed separately; frontend102 and6 mock browser E2E pass. No real student's data was cleared. [Spec](specs/S40-complete-data-deletion.md), [recovery and remaining Storage fault gate](deployment/data-deletion.md). These changes are on the implementation branch, not main.


## Post-hackathon retrieval regressions — review branch, 2026-11-24

Synthetic searches returned removed materials/posts and direct reads exposed removed material excerpts; six initial assertions failed. S41 filters owned non-removed parents before lexical/vector candidate limits and direct reads.11 focused cases now pass, including vector crowding and a foreign-parent mismatch. Historical citation resolution deliberately remains available with changed/removed status, and current tool results retain changed status. No live course sources/model calls; no claim that the later embedding/publication/freshness plan is complete.


## Post-hackathon Canvas absence regressions — review branch, 2026-11-24

Mocked HTTP plus local DB reproduced files disappearing after a capped second import, a module-only fallback, or403 on a later file page. Non-list JSON was treated as an empty successful listing and could remove all previous files. S42 marks truncated/module lists incomplete and rejects malformed list payloads.20 new cases and66 focused connector/pipeline checks pass; complete shorter listings still remove real absences. These are fixture reproductions, not fresh live Canvas failures. Full discovery and permission changes remain separate policies.


## Post-hackathon presence-restoration regressions — review branch, 2026-11-24

Import→removal→identical return left item sources, posts and files removed; changed course links could also stay removed. Canonical merge omitted the “is back” status event. Five original synthetic DB regressions reproduced this. S43 restores observed presence separately from content, preserves IDs/hash/version/chunks, avoids unchanged reprocessing, and emits one appropriate back event. Nine new cases cover concurrency, multi-source items, genuine field changes, submitted state and owner isolation. Failed/missing indexing recovery is still separate work.


## Post-hackathon indexing-delivery regressions — review branch, 2026-11-25

A source could commit before a later fetch failed, losing its in-memory processing request. S44 adds private encrypted transactional intents and leased recovery. Tests also reproduced metadata runs stranded by callback failure and a real Procrastinate unique-key failure when a running job retried beside a replay. Delivery now tolerates duplicates through execution/completion guards.16 new cases and644 backend checks pass; failed-processor retry/classification and source publication/disconnect races remain separate gates. Live Gemini synthetic chat/app G01 checks pass; this is not a fresh real-course retrieval evaluation.


## Post-hackathon processing retries — review branch, 2026-11-25

Failed embeddings/Storage could leave processing failed while queue work reported success. S45 persists bounded repair with safe stop categories, protects replacement-source state, and recovers orphan delivery without overriding active work. Review regressions also proved stale recovery could reopen a newly blocked error, busy locks could stall all recovery, and abandoned replacements could avoid the attempt budget.32 new cases/full676 backend tests pass after fixes. These are synthetic fixture reproductions; successful publication/disconnect races remain the next gate.

## Post-hackathon import/disconnect races — review branch, 2026-11-27

Synthetic two-session tests reproduced overlapping imports, writes after disconnect and old
authentication errors marking replacement connections expired. S46 serializes actual source
imports across scopes, binds jobs to private credential revisions, and guards record/removal/status
publication.30 new tests include real queue cancellation, duplicate delivery, entered-transaction
draining, same-secret reconnect, direct secret replacement and canceled lock cleanup. Full706
backend tests pass/1 optional Storage skip. These are fixture reproductions, not newly observed live
platform failures. Successful processing/Storage publication remains a separate gate.

## Local launcher configuration overwrite — review branch, 2026-11-27

Starting the production web demo followed a pre-existing web `.env.local` symlink into the root
`.env`, replacing backend settings with public web variables. Worker startup then refused missing
configuration. S47 replaces the destination link atomically and rejects directory destinations.
Seven failing-first synthetic shell cases now pass; a real web relaunch preserves root settings.
Local repair verified no encrypted credentials/payloads needed the old key; imports were retained.
This is a local configuration/launcher defect, not a new Canvas authentication failure.

## Processing publication races — review branch, 2026-11-27

Synthetic tests reproduced stale material/post publication after source changes/removal/ABA,
late timed-out uploads overwriting a newer logical file version, old queued payloads adopting
today's parent revision, and stale status/factory failures affecting replacement work. S48 adds
private source/persisted intent revisions, parent serialization and atomic guarded DB publication.
Review regressions also caught retry-stop reopening and unrecoverable fourth-attempt migration
states; budget/stops are now preserved with explicit recovery.35 new cases/full748 backend pass,
1 optional Storage skip. These are fake-provider/Storage reproductions, not fresh live-platform
failures. External-download grant fencing and object orphan reconciliation remain open gates.

## External download credential races — S49 review branch, 2026-11-28

Synthetic worker/HTTP cases cover missing/replaced/disconnected/ABA/unbound grants, redirect and
response races, replacement during embedding and during credential load, direct unbound worker
calls and stopped-state recovery.22 new cases/full770 backend pass,1 optional Storage skip. Manual
redirect checks preserve full-origin boundaries (including explicit port0), bound loops and never
restore bearer after crossing origins. Cached inline processing after disconnect still works.
Dev browser/API before/after checks passed; no real LMS availability claim. Full SSRF policy and
Storage orphans remain separate gates.

## Embedding output contract — S50 review branch, 2026-11-28

Synthetic responses reproduced invalid vectors publishing, extra/misaligned batch outputs,
and processor errors after unnecessary candidate upload. S50 validates count/index/shape/numeric
and normalized-vector contracts before upload and final serialization; query failures retain
text-search fallback.24 new cases/full794 backend pass,1 optional Storage skip; frontend102/6
browser/static and before/after real dev checks passed. Public provider identities are explicit,
but legacy chunk provenance is not yet persisted or filtered. RS07 remains open for that next
feature; no real provider/private-data re-embedding was run.

## Persisted vector provenance — S51 review branch, 2026-11-28

The prior index had no stored identity and unchanged-content checks compared text alone. S51
leaves old/raw vectors unverified, stamps only newly generated stable identities, and requires a
matching query fingerprint for vector candidates. Lexical evidence remains usable. Root review
also reproduced identity mutation during unchanged-read completion; both material/post paths
now validate inside their guarded completion.21 new cases/full815 backend pass,1 optional Storage
skip;102 frontend/6 browser/static and before/after dev checks passed. No private-data backfill or
paid-provider call was run; consented migration/cutover and filtered ANN recall remain open gates.

## Embedding staging review — S53 branch, 2026-11-30

Synthetic review regressions, not fresh live Canvas findings: mutable provider output could
poison an earlier batch; identity could change during awaited preflight; a CLI override could
stage fake vectors in production; known duplicate upload errors could delete a pre-existing
object; and redirects could be reported as successful upload or followed by an injected client.
Eight additional red cases reproduced these before fixes. Copied/fully validated vectors,
immediate identity checks, production refusal, strict conflict ownership and explicit no-redirect
2xx transport now cover them.45 new tests/full887 backend pass; actual local Storage synthetic
stage/replay/clear-data passed. Atomic live cutover is still separate; no real student content was
re-embedded by these checks.
