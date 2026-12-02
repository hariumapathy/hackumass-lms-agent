# Student-launch readiness — 2026-12-02

**10 core launch workstreams remain**, plus **5 expansion packages** for the broader requested
product. These count roadmap packages, not individual feature specs/PRs. Each package can require
several sequential spec → test/design/implementation → red tests → code → verification cycles.
Merging S37–S53 consolidates completed work; it is not a deployment or student-launch approval.

## Core: invited Canvas-first student pilot

| # | Workstream | Roadmap | Remaining acceptance |
|---|---|---|---|
| 1 | Finish data recovery | P01/P03 | Storage orphan reconciliation, stale-active-worker recovery, remaining sync bootstrap/freshness gates and deletion/restore interaction |
| 2 | Finish trustworthy search | P04 | Atomic staged-index cutover/rollback, preserve citations, evaluate evidence/injection/coverage and retrieval quality |
| 3 | Durable AI usage limits | P05 | Shared persistent accounting/reservations, per-user/global limits, failure reconciliation and answer-quality checks; keep Gemini, defer provider-shopping |
| 4 | Production infrastructure and operations | P06 | Hosting/config, ephemeral migration+DB/browser/build CI, HTTPS/SSE/readiness, resource/file-fetch/viewer protections, monitoring and backup/restore drill |
| 5 | Google app sign-in | P07 | Eligibility/linking policy, configured provider/redirects, callback protections and consenting real UMass sign-in verification |
| 6 | Guided platform/course setup | P08 | Optional source choice, metadata discovery before import, persistent course selection, later additions/reconnects and novice recovery flow |
| 7 | Hosted calendar subscriptions | P09 | HTTPS/private feed isolation, rotation/deletion, time/DST fidelity and observed Google/Apple refresh behavior |
| 8 | Course-scoped chats | P15 | General/course scopes enforced server-side across tools/history/citations; preserve Sessions; optional projects/controlled memory separately gated |
| 9 | Responsive student UI | P16 | Modern maroon navigation/chat/streaming states, accessibility/mobile/keyboard/scroll behavior and novice task study |
| 10 | Pilot and launch acceptance | P00/rollout | Named owners/cohort/support/budget, synthetic staging, consented team checks, invited students, fix observed blockers and approve promotion |

This is a prioritization/counting view of the existing plan, not10 newly Ready specs. Several
areas already have working prototype pieces. None is certified complete merely because that
prototype worked at the hackathon. Google/institutional/vendor approvals remain external gates.
Deploying synthetic staging can happen earlier; student access waits for the relevant gates.

## Expansion: full requested integration scope

| Package | Work remaining |
|---|---|
| P10 | Hosted Gradescope/Piazza access and normal MFA/session architecture |
| P11 | Separate Google data grants, Calendar reads and approval-bound writes |
| P12 | Incoming updating ICS plus clearly labeled snapshot uploads |
| P13 | Gmail connector with required external approvals and bounded read-only import |
| P14 | Campuswire/Echo360 feasibility and a separate professor/role model |

If all integrations are required on day one, these become launch gates too: **15 major packages
in this accounting**, still not a promise of15 PRs. Campuswire/Echo360 feasibility and institutional
consent can constrain the final supported set; do not invent a supported integration.

## Completed baseline

S37–S53 implement startup/JWT/account isolation, resumable deletion and worker fences, source
presence/listing correctness, durable processing/retry/publication/download guards, local launcher
safety, embedding identity/vector validation, matching-space search, bounded preview and approved
encrypted staging. S53 does not publish rebuilt embeddings to live search.

Latest pre-merge acceptance:887 backend tests passed/1 optional local Storage skip,102 frontend,
6 mock browser and lint/types; actual local Storage synthetic stage/replay/clear-data passed on
2026-11-30. The2026-12-02 merge session repeated887 backend/1 optional skip,102 frontend,6 browser, lint/types
and production build, and records exact current results
in [devlog](../devlog.md) and [merge handoff](../handoff/merge-cleanup-2026-12-02.md). No new real
Canvas/Google/paid-provider verification or hosting deployment is implied by this merge.

Details/dependencies: [implementation plan](../post-hackathon/implementation-plan.md).
