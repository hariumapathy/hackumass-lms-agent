# Student experience implementation plan

**Status: Implementation authorized by the user’s 2026-12-08 continue request.**
Per-feature specs still require review, red tests and independent acceptance before merge.
**Date:** 2026-12-02 · **Baseline:** main `f1b6bd6` · **Planning branch:** `codex/student-experience-plan`.
This is the proposed priority amendment to the original P00–P16 roadmap. Three planning agents
inspected identity/setup, calendar/chat boundaries, and UI/index/sync; the coordinator reconciled
their findings. A second peer pass confirmed the corrected setup/bootstrap, source-selection,
history-context and calendar boundaries; no remaining concrete planning blocker was found.
No application code, schemas, services, secrets or dependencies changed.

## Proposed delivery order

| Phase | Student-visible result | Existing work to extend | Main implementation owner |
|---|---|---|---|
| 1. Google sign-in | Sign in, resume the right account and setup state | Supabase Google PKCE, S38 issuer checks, S39 identity isolation | Identity/backend agent + frontend partner |
| 2. Guided platform/course setup | Choose supported platforms, connect, choose classes, reach Today; add more later | S31 connection components, S46 grant fences | Data/sync agent; frontend consumes reviewed contract |
| 3. Hosted Google Calendar subscriptions | Subscribe to deadlines and approved study blocks | S25 private ICS feed and existing calendar controls | Calendar/backend agent |
| 4. Course workspaces and chats | General/course chats with aligned tools/history; optional projects and explicit memory controls | S36 conversations/Sessions, S41/S51 retrieval | Agent/backend owner, then frontend owner |
| 5. Modern UMass-inspired UI | Clear maroon Today/course/chat surfaces, smooth navigation and mobile/streaming behavior | S35, Next16/Tailwind/Radix, existing SSE | Frontend/design agent |
| 6. Search-index cutover | Safely publish approved rebuilt embeddings with guarded rollback | S50–S53 identity, preview and encrypted staging | Data/index agent + independent lifecycle review |
| 7. Remaining sync reliability | Recover transient failures, show truthful progress and handle interrupted work | S40/S44–S49 deletion/outbox/retry/publication/download fences | Data/sync agent |

Feature merge order follows these phases. Planning/prototypes and independent tests can proceed
in parallel against reviewed interfaces. Index publication and the remaining recovery features
stay after the user-facing work, as requested. Necessary selection/scope correctness is part of
phases2/4 and cannot be postponed to phase7.

During phases1–5 use synthetic data and invited/flagged staging. Full student rollout still waits
for later index/recovery checks plus the unimplemented budget, hosting/backup and pilot gates in
[launch readiness](../deployment/launch-readiness.md). This plan does not claim those gates vanish.

## Defaults proposed for approval

- Keep Gemini and the existing application stack. No provider/framework/chat-SDK migration.
- Start with invited test users; both Google and retained email-link entry paths obey the same
  server eligibility rule. Broader UMass signup is a later configuration/policy expansion.
- Google signs into this app. It does not grant LMS, Gmail or personal-calendar access.
- Canvas is optional. A student may finish without sources and connect later. Hosted Gradescope/
  Piazza controls follow server capabilities; their existing local login flow is preserved.
  A separately approved hosted-login implementation is needed before advertising them as hosted.
- New accounts discover course metadata first, then choose classes before content import.
  Existing imports are retained through migration, with their current classes initially selected
  until reviewed. Do not reset/seed or silently import additional classes.
- Deselection stops future import/current discovery, search, Today and feed inclusion for that
  selection. Saved history/citations remain owner-readable with an inactive/archived label; no
  fresh course-chat turn for an inactive class until it is selected again. Deselection is not
  deletion. Define source-link/canonical-course visibility precisely in phase2's contract.
- Calendar v1 means **our private schedule → Google Calendar subscription**. Reading a personal
  calendar, availability, direct event writes, Gmail and inbound ICS stay separate later features.
- Projects are optional within a course, never required to ask a question. Cross-chat memory is
  explicit save/view/edit/forget with bounded context; no silent global student-memory pool.
- Minimum HTTPS/synthetic staging needed for OAuth/calendar verification is a supporting dependency.
  Provider accounts/domain/billing access are external setup gates, not something code can invent.

## Workflow required for every subfeature

1. Create a narrow spec and acceptance criteria; number its test cases. Write design and
   implementation plans including contracts, migration/rollback and affected files.
2. Coordinator + another agent review it. Assign the next free S54+ ID centrally and mark Ready.
   The branch names below are proposed slugs, not already-created feature branches or Ready specs.
3. Write tests first and run them against the old behavior. Save meaningful red evidence.
4. Implement the smallest passing change on that subfeature's own branch/worktree.
5. Run targeted and relevant full tests, lint/format/type checks, generated-type parity and build.
   Start/check the real dev server before and after; verify actual desktop/phone behavior when UI
   is affected. Use synthetic users, fake embeddings/scripted models and mocked platform responses.
6. Independent agent and coordinator review the diff, not only the author's summary. Reproduce
   concrete review bugs with red tests before fixes; verify no owner/scope/citation regressions.
7. Update spec/index, devlog, own progress and rollout/handoff; commit and push. Include screenshots,
   exact commands/counts and honest external-check limitations in the PR.
8. Coordinator merges green reviewed PRs into main in dependency order, checks main CI, then deletes
   the merged remote branch. A failed or externally unverified feature stays draft/disabled with
   the remaining gate recorded. No force pushes or merging broken work to make progress appear complete.

Approval of this plan authorizes this workflow and coordinator-reviewed merges for its features.
Material scope/permission/cost changes return to the user; routine implementation choices remain
with the coordinator. No production student launch, private-content bulk rebuild or unrelated
service purchase is implied by plan approval.

## Phase1 — Google identity

**Current evidence:** Google `signInWithOAuth`/PKCE and callback already exist behind a feature
flag. Callback routes by connection count, not persistent setup completion. Production eligibility
and a consenting real UMass flow are not verified. Keep the existing browser client; no SSR auth
rewrite is justified by this task.

**Design/implementation:** define invited-user/account-linking policy from trusted provider/Auth
identity data, enforce it in backend access as well as signup, introduce the minimal owner-scoped
setup-completion/version contract needed for callback routing, configure Google→Supabase callback
and Supabase→app redirect allowlists, improve cancellation/expired-code recovery, then route from
server setup state. Do not construct a SPIRE redirect, collect passwords or bypass institutional MFA.
A domain chooser hint or a client email suffix is not authorization. Preserve existing auth IDs,
private workspaces and S39 late-response/logout fences.

**Branches:** `codex/google-identity-policy` → `codex/google-signin-flow`.
**Areas:** web auth backend/callback/sign-in; API auth dependency; reviewed eligibility storage/hook;
ignored configuration examples/runbook. Identity requests no Calendar/Gmail data scopes.

**Red tests:** AUTH-T01 invited vs denied user across Google/email/existing-session API access;
T02 cancel/expired/replayed callback and missing verifier; T03 redirect allowlist/account mismatch;
T04 account linking cannot merge another workspace; T05 late callback cannot replace a newer login;
T06 new/incomplete/completed setup routing follows server state, not connection count.

**Done:** automated tests pass and one consenting UMass tester completes the configured staging
flow. If tenant/admin access blocks it, record the actual blocker and keep the feature disabled;
continue independent mock-backed work without claiming live sign-in works.

## Phase2 — Platform and class setup

**Current evidence:** wizard progress is localStorage; Canvas is mandatory for its finish button.
Canvas connect immediately queues full import; no metadata-only connector discovery operation
exists. Scheduler runs full scopes, and POST /sync currently ignores its supplied course_id.
Static UI platform availability disagrees with production's disabled hosted-browser capability.

**Design/implementation:** expand phase1's minimal setup state into versioned preferences and
capabilities (phase1 owns completion/routing; phase2 owns source/course workflow). Then add
bounded worker-owned course discovery bound to connection/grant revision and an explicit selected
course/source policy. Validate stale discovery IDs and freeze canonical ownership/visibility before
UI and course-chat code consume them. Selection applies to individual source links within a
canonical course: selecting Canvas cannot expose deselected Piazza posts/chunks/URLs for the same
class. Multi-source items and current field authority are derived only from eligible selected
sources; keep a shared item when at least one valid selected source remains. Connect queues
discovery in the new flow; confirmation
admits content import. Enforce selection/revision at admission AND publication across connect,
manual/scheduled/agent refresh, recovery, removal inference and canonical merge. Excluding a class
from a selected subset is never evidence it was removed from the LMS. Any supported source in
this new flow must implement safe discovery/selection before it is advertised. Newly selected
Piazza classes get a bounded initial bootstrap even if their posts predate the connection cursor;
that minimum correctness belongs here, with broader per-item optimization deferred to phase7.

UI: platforms → supported connection flow → classes/current vs other terms → per-source progress
→ Today. Selected sources may fail independently; no-source completion and later add/reconnect are
supported. Imported metadata, content preparation and searchable readiness are distinct states.
Use plain student wording and actionable recovery; no terminal/provider controls in the main flow.

**Branches:** `codex/setup-state-capabilities` → `codex/course-discovery-selection` →
`codex/guided-setup-ui`. Data/backend owner publishes OpenAPI/types/mocks before UI integration.
**Contracts:** setup completion/version; server capability catalog; discovery identity/expiry/grant;
selection revision and selected-source visibility; compatible existing-account migration.
Proposed resource names/SQL fields get their exact contract review in these specs, not silent UI assumptions.

**Red tests:** SETUP-T01 no Canvas/no sources can finish/add later; T02 cross-device resume and
owner isolation; T03 hosted unsupported controls absent; T04 discovery fetches no assignments/
files/posts before confirmation; T05 foreign/stale/replaced-grant selection denied; T06 every job
path and late publication honors deselection; T07 partial discovery does not remove retained
classes; T08 course-specific refresh uses the correct authorized links; T09 optional failures and
320/375/768/1280px keyboard flows remain usable; T10 legacy imports/history survive migration; T11 partial source-link deselection/canonical merge
cannot leak excluded-source fields or remove a surviving shared item; T12 newly selected Piazza
classes import older fixture posts despite a later platform-wide cursor.

**Done:** a new synthetic student chooses one of two classes and only that class's content is
imported/exposed as current; a second browser resumes setup; deselection during a run wins.

## Phase3 — Google Calendar subscriptions

**Current evidence:** owner-private ICS, approved-block filtering, stable UIDs, rotation and link
controls already work locally. Opening/downloading a link currently marks setup “Added” without
observing subscription/import. A real hosted proxy/CDN configuration is not checked in/verified.

**Design/implementation:** publish the existing feed over publicly reachable HTTPS in synthetic
staging; verify public base URL, bearer-link redaction in app AND edge logs, no shared CDN caching
and owner isolation. Anyone holding the secret feed URL can read its exported schedule; Google
receives that URL when subscribing. Feed requests are not protected by the student's Google
sign-in session. Review feed cache headers explicitly. Give Google “From URL” instructions
and a convenience handoff without depending solely on an undocumented deep link. Say “Calendar
opened” until the student confirms setup; never claim Google verified it from a button click.
Persist confirmed/skipped setup separately from connection permissions. Local .ics download is a
snapshot, not an updating subscription. Keep Apple/Outlook compatibility; Google is the first
manual acceptance target. Provider polling has no app-controlled refresh deadline; rotation/
delete revokes future origin access, not copies already fetched by a calendar app.

**Branches:** `codex/hosted-calendar-feed` → `codex/google-calendar-setup`.
**Contracts:** retain existing feed/approval/SSE shapes; proposed cache-header/setup-state changes
are reviewed. A subscription requires no Google Calendar API grant or personal-calendar reader.

**Red tests:** CAL-T01 two owners/unknown/rotated/deleted/pending-clear links through proxy;
T02 zero synthetic feed secrets in logs/analytics/cache; T03 stable UID/SEQUENCE, DST, updates and
approved-only sessions; T04 click/download cannot claim verified completion; T05 local/private
addresses offer snapshot flow; T06 a failed/skipped calendar step does not block setup.

**Done:** Google subscribes to a synthetic HTTPS feed; initial events, a changed deadline and an
approved study session are observed, with actual delays recorded. No real student schedule is
needed. Without hosting access, code may be reviewed behind a flag but this manual gate stays open.

## Phase4 — General/course workspaces, projects and memory

**Current evidence:** the course Ask button pre-fills a generic prompt. Conversations/ChatRequest
lack persisted course scope; tools and direct chunk/material lookups are only owner-scoped.
Invalid explicitly supplied conversation IDs can silently create another conversation. A missing
course-platform link can broaden refresh to the whole platform. A selector alone cannot fix this.

**Design/implementation:** additive owner-validated immutable conversation scope; existing chats
remain General with original IDs/history/tools. General uses selected courses; a course run loads
its persisted context and cannot widen it through model arguments, guessed IDs or a stale URL.
Explicit invalid conversations fail before writes/provider activity. Enforce scope across every
read/search/history/citation/study/refresh path, inherited defaults, exam/item pairing and canonical
course merges. A missing platform link means unavailable, never a broader refresh. Original file
endpoints remain owner-authorized; scoped retrieval/citation creation cannot discover a different
class's file. Course changes create a new chat; no relabeling mixed historical conversations.

Then add course entry/navigation, visible General/course/term labels and per-chat draft/scroll/
SSE ownership. Lightweight one-level projects group chats/saved tools within the same course.
Explicit save/view/edit/forget controls can store course/project learning goals; automatic summaries
stay chat-local. Never concatenate all old chats, treat memory as instructions, or let an old
remembered deadline outrank a current source. History/context budgets are part of this feature.
Optional project use must never block “Ask about this class.” Core course-chat enforcement and
navigation unlock phase5; optional project/memory increments remain separately flagged/reviewed
and need not delay the main UI.

Selection/eligibility changes bump a context generation. Archived transcripts remain readable,
but new turns must not concatenate prior-generation history/summaries or ineligible course/project
memory into model context. Start a fresh model-context boundary when provenance cannot be proven,
with an honest student message, rather than guessing which substrings are safe. Preserve displayed
history; check scope/selection generation during tools and completion, fencing stale active runs.
This applies equally to General chat. Authentication expiry alone follows the existing explicit
cached-data policy; it is not silently treated as deleting every saved course record.

**Branches:** `codex/chat-scope-contract` → `codex/course-chat-enforcement` →
`codex/course-chat-navigation`; then separate `codex/course-projects` and `codex/course-memory-controls`.
**Contracts:** nullable owner/course FK with null explicitly General, immutable scope, optional
project with matching owner/course, additive list/create/summary/detail types, selection/merge/
archive semantics. Keep SSE event types unless a separately reviewed extension is necessary.

**Red tests:** CHAT-T01 old chats remain General/readable; T02 foreign/invalid/conflicting scope
rejected before writes/model calls; T03 scripted model attacks every direct/read/write tool and
citation with another class's IDs; T04 missing-link refresh never broadens; T05 source selection,
merge/deletion and mid-run changes cannot widen context; T06 navigation/account switches retain
stream/draft ownership; T07 Sessions rename/delete/saved tools persist; T08 project boundaries and
explicit memory deletion/provenance; T09 bounded history and stale memory cannot replace current evidence;
T10 an old General turn/summary/memory referencing a deselected source cannot re-enter a new answer.

**Done:** two synthetic users with two similarly named classes cannot mix context; General still
answers permitted cross-course questions. Student-approved study writes and source access remain
intact. Rolling back enforcement disables course chat instead of serving it through unrestricted code.

## Phase5 — Modern maroon student UI

**Design/implementation:** prototype Today → course → question → saved quiz/project on desktop
and phone, then extend existing tokens/components/navigation. Maroon accent, calm reading surfaces,
clear scope and one primary action per state; account/provider configuration stays under Settings.
Keep Next16/Tailwind/Radix and existing SSE rather than migrating frameworks. Read installed Next
docs before frontend changes. Review/pin any frontend-design, interface/a11y and React-performance
skills before use; inspect license/instructions and credit copied external code. No skill installs
or new dependencies in this planning phase.

Measure current production-build route/network/render behavior before optimizing. Improve transcript
rendering only where measured; preserve terminal text/citation/study-card order, Stop/partial error,
scroll-up/Jump to latest, focus and phone keyboard behavior. Never auto-rePOST a disconnected chat
without an idempotency contract. Chat SSE does not make LMS data instantly fresh; retain honest
source timestamps and existing polling until the appropriate later feature changes it.

**Branches:** `codex/student-ui-prototype` → `codex/student-ui-navigation` →
`codex/student-ui-streaming-a11y`. Prototype uses synthetic state; implementation follows phase4 contracts.

**Red tests/evidence:** UI-T01 widths320/375/768/1280, zoom/long titles/IME keyboard; T02 focus,
keyboard/screen reader/contrast/reduced motion; T03 burst SSE ordering, terminal flush and Stop;
T04 warm route changes do not reload the document or lose scope/draft/scroll; T05 no per-token
full-transcript remount; T06 citations/approval/quiz interactions remain usable; T07 empty/loading/
error recovery; T08 representative novice-student task study, proposed4-of-5 unaided success.
Performance thresholds are agreed from measurements, not invented speed guarantees.

**Done:** coordinator reviews before/after screenshots and real interactions, regression tests
pass, and novice failures drive iteration. Automated scores alone do not certify usability/accessibility.

## Phase6 — Publish staged search data, then guarded rollback

**Design/implementation:** review a private publication receipt/generation schema and deletion
coverage first. Read/authenticate exact S53 artifact; independently revalidate owner/selection,
source/intent/chunk/text/account/target evidence. Capture and read-verify encrypted old vectors and
nullable fingerprints for rollback before change. Design consistent lock order and compare-and-swap
proof against concurrent processors/source merges; no external I/O inside the publication transaction.
Atomically update only the exact existing chunks' vectors/fingerprints plus receipt; preserve IDs,
text, versions, current flags and historical citations. No model calls in apply; no guessing old provenance.

Implement idempotent operator apply, crash recovery and a separately guarded rollback. Rollback
refuses a changed source/chunk/installed generation; it cannot resurrect cleared data or replace
newer work. Include receipt/artifact removal in account clear-data. Keep existing compatible
readers during rollout; if broken, disable apply and roll forward instead of restoring unsafe search.
Controlled real-data rebuilding/evaluation remains explicitly consented and bounded.

**Branches:** `codex/index-publication-contract` → `codex/index-atomic-apply` →
`codex/index-guarded-rollback`. Contract/schema changes get independent backend/data review.

**Red tests:** INDEX-T01 foreign/tampered/stale artifact never changes data; T02 partial failure
leaves old generation intact; T03 crash before/after commit and replay produce one receipt/result;
T04 concurrent source/process/merge/delete wins correctly; T05 IDs/citations and current flags
unchanged; T06 rollback restores exact prior vectors/NULL fingerprints only for the untouched
installed generation; T07 clear-data includes receipts/artifacts and cannot be undone by rollback.

**Done:** synthetic apply/failure/restart/rollback drills pass before any approved real-course trial.
Staging an artifact and changing settings alone never counts as publishing a valid index.

## Phase7 — Remaining reliable sync

Split remaining actual audit findings into independent specs/branches:

| Branch proposal | Change and required red evidence |
|---|---|
| `codex/source-error-recovery` | Retry transient source errors with bounded backoff/health; revoked auth still asks reconnect. Current due_connections selects only active connections. Outage/restart/fairness/no-auth-bypass tests. |
| `codex/refresh-deadline-progress` | One request deadline, bounded pool usage and truthful imported/preparing/searchable status. Slow/mixed-source timeouts and cancellation tests; no whole-platform fallback in a course request. |
| `codex/piazza-course-checkpoints` | Broader per-class/item overlap/checkpoint recovery beyond phase2's mandatory new-class bootstrap. Older history, malformed replay and unchanged-post no-refetch fixtures. |
| `codex/fenced-worker-recovery` | Recover truly abandoned active work using ownership/lease fencing or drain, preserving Procrastinate acknowledgment/retry budgets. Kill/restart/takeover-versus-live-worker/ABA tests. |
| `codex/storage-orphan-reconciliation` | Bounded dry-run/reconciliation of unreferenced objects, retaining live uploads, staging/rollback artifacts and other users' data. Crash windows, grace periods, deletion and active-upload races. |
| `codex/source-fetch-evidence-bounds` | Finish already-audited destination/parser/resource limits and consistent untrusted-content handling; existing bearer-origin fencing alone is not destination isolation. Redirect/DNS/private-address/oversize/parser-bound fixtures; preserve GET-only behavior. |

S40/S44–S49 guarantees remain acceptance regressions throughout; do not relax them to make recovery
appear successful. Tests never hit real platforms/providers. **Done:** restart/outage/race matrix
and scoped multi-source fixtures pass; manual consenting source checks are recorded separately,
with observed freshness and remaining external failures shown honestly.

## Multi-agent operating model after approval

Use up to3 feature agents plus the coordinator, with an independent reviewer role rotated between
agents. Each implementation agent gets its own branch AND worktree. A branch belongs to one
bounded spec, not a whole multi-month package. No commits to another agent's worktree.

Every handoff packet includes: student task; exact base SHA; Ready spec/design/test IDs; accepted
API/schema/type fixtures; allowed files; ownership/scope/deletion invariants; migration/rollback;
commands/toolchain; known blockers; merge dependencies; last red/green evidence; next steps.
Do not hand agents raw credentials or the entire historical chat as their only context.

- Backend/data owners publish reviewed contracts before frontend owners implement against them.
  Migrations/generated types/shared auth/context files have one designated writer per change.
- Independent mock-backed UI/prototype/tests can run alongside backend work. Dependent execution
  waits for the contract; no speculative competing schema changes.
- Prefer isolated databases for parallel integration suites. Otherwise serialize all shared local
  DB tests and pause the real worker; existing fixtures/recovery jobs can interfere globally.
- Respect one Next dev server per checkout; separate worktree ports and mock E2E ports. Coordinator
  owns final integrated server reload and verifies the served build before reporting completion.
- Coordinator reviews each PR's actual code/tests and external evidence, rechecks main after merge,
  and records one accurate devlog checkpoint per meaningful piece. No author self-certification.

## External setup / approval boundary

Implementation can start with fixtures and existing local tooling. Live acceptance needs Google
Cloud OAuth client/provider configuration, exact Supabase/app callback allowlists, hosted HTTPS
origins, and a consenting UMass tester. Subscription verification needs a Google Calendar account
and reachable synthetic feed. Configure secrets in ignored files/service settings, never chat/git.
If access is unavailable, keep the gate explicit and continue independent authorized work.

Durable spending limits, full production/backup/incident readiness, hosted GS/Piazza access, Gmail,
personal Google Calendar grants, inbound ICS, Campuswire/Echo360 and professor roles are not
silently added to these seven phases. The remaining launch checklist still governs public access.

## Primary references and evidence

Code paths inspected: web auth/callback/onboarding/calendar/course/chat components; API schemas and
chat/calendar/connection routes; chat repositories/runtime/tools; sync jobs/merges and S53 staging.
No new test/runtime/provider result is claimed by this planning review. The last merged baseline
remains887 backend/1 optional skip,102 frontend/6 browser/build/static checks from consolidation.

Official references checked2026-12-02:
- [Supabase Google sign-in](https://supabase.com/docs/guides/auth/social-sign-in/auth-google),
  [PKCE](https://supabase.com/docs/guides/auth/sessions/pkce-flow),
  [redirect allowlists](https://supabase.com/docs/guides/auth/redirect-urls).
- [Google calendar subscription help](https://support.google.com/calendar/answer/37100?hl=en):
  desktop From URL subscription; no refresh SLA assumed here.
- [UMass Google Workspace](https://www.umass.edu/it/google-workspace): institutional Google service
  availability is not proof that this third-party app is permitted for every account.
- [Earlier course/workspace UX design](course-chats-and-ux.md) for reviewed design/skill references;
  install/version/license decisions still belong to the approved feature workflow.

## Approval requested

Approve the seven-phase priority/order, the defaults above (invited users, optional Canvas,
Google subscription v1, optional projects/explicit memory), and the coordinator-reviewed TDD/
branch/merge model. After approval, prepare the first narrow Google identity spec and start its
red tests. If a default differs from the intended product, adjust this document before coding.
