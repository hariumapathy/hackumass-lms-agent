# Pitch kit

Living document: **update it whenever a feature lands or changes** (AGENTS.md rule). At the end this is what we present from. Keep it honest: only claim what the demo actually does; mark planned items as "next".

**Competing in: [HACKUMASS] Best UMass Hack** (+ automatic grand prizes). Frame every part of the story around UMass students, UMass platforms and UMass adoption.

## One-liner
**One login, every class.** An AI study partner that already knows your Canvas, Gradescope and lecture recordings, so you stop hunting across five sites.

## 30-second version
UMass students juggle Canvas, Gradescope, Piazza, Echo360 and email every week. Deadlines move, slides are scattered, and ChatGPT knows none of it unless you upload everything by hand. We built an agent that **syncs your courses automatically**, shows **one Today view** of what's due and what changed, and helps you **study with answers that cite the exact slide or lecture timestamp**, and those links are verified so the AI can't make them up.

## 3-minute demo script (live)
Full click-by-click script with lines to say: **[demo-script.md](demo-script.md)** (about 2:45, Hari's real live data: Today → Chat study set with verified citations + in-app PDF → Sessions → calendar Add → close).

**Backup:** press Try again once, then continue from Sessions with a rehearsal study set; if the stack is down, play the recorded video. Never reset the database on demo day.

## Architecture (for the slide)
See the diagram in [03-architecture.md](../03-architecture.md#system-diagram). Talking points:
- **Sync first, agent second:** a worker copies course data into one database; the AI only reads that database.
- **No passwords:** Canvas token; Gradescope via a one-time browser login with Duo; Piazza via its own login window (saved session).
- **Verified citations:** the model cites chunk IDs; our code resolves them to real links.
- **Any model:** Google Gemini by default (free tier), OpenAI/Claude optional, all tested with a golden-question script.

## Judging criteria mapping
See [hackathon.md → Judging criteria](../hackathon.md#judging-criteria--how-we-score).

## Likely judge questions
| Question | Answer |
|---|---|
| Isn't this NotebookLM / ChatGPT with connectors? | They don't sync Gradescope/Echo360, don't remember changes, don't merge duplicates, don't verify links. See [01-vision](../01-vision.md#differentiation-vs-notebooklm-or-claudechatgpt-plus-connectors) |
| Do you store my password? | No. Canvas uses a revocable token; other sites use a one-time browser login with Duo; sessions are encrypted |
| What if the AI hallucinates? | Deadlines come from database queries, not the model; citations are validated against what tools returned |
| Could UMass adopt it? | Yes: an LTI 1.3 app + Canvas developer key, data on university infrastructure, campus-hosted model |
| What did you build vs. reuse? | See [devpost.md → Credits](devpost.md#credits-external-code) |

## What actually works (update as features land)
| Feature | Status |
|---|---|
| Repo, scaffolding, CI (S00) | ✅ |
| API + streaming contract with mock data (S02) | ✅ |
| Real sign-in checks on every API call: Supabase tokens, chat rate limit, private logs (S20) | ✅ including stored profiles |
| Database with per-student privacy rules (S01) | ✅ on main (PR #8) |
| Backup demo semester: 4 UMass courses, deadlines, announcements, slides, lecture transcripts, a moved midterm (S03) | ✅ on main (PR #8), loads in ~1 s |
| AI agent on Gemini: answers deadline + material questions with tools, streams progress (S21, S22) | ✅ on the seeded semester in the DB (and the mock); real Canvas data verified on Neal's laptop |
| Verified citations: made-up or unreturned sources are dropped, quotes checked (S23) | ✅ |
| Flashcards / quizzes / study plans where every item cites a real source (S24) | ✅ backend (UI cards: S33) |
| Agent evals: 15 golden student questions incl. a prompt-injection test (S26) | ✅ **13/14 pass on the seed (93%)**, ~9 s per answer, ~half a cent per question |
| Student app on phone + laptop: sign-in, Today view (deadlines, "moved" alerts, source links), course pages, chat with streaming progress and clickable citations, study plan / quiz / flashcards, Add/Skip study sessions, guided onboarding, Settings incl. Delete my data (S30–S34) | ✅ complete on the demo semester; screens show live data as each backend endpoint is wired (chat + study sets already live) |
| Demo mode with no backend at all ("Continue with demo data"): the backup demo always works | ✅ |
| Live Canvas connection → worker → database → Today/course pages; disconnect and automatic view refresh | ✅ verified on Neal's laptop with eight real courses; correct UMass host; production navigation |
| Real material citations | ✅ Gemini answer with a real syllabus page and announcement citation verified |
| Calendar file and saved study-session approvals (S25) | ✅ verified live 2026-11-14 (Soumith): real Gemini proposes → Add puts it in the private calendar file, Skip keeps it out. Local demo = download + import; auto-subscribe needs a public HTTPS API |
| Live Gradescope login + imports (S13/S14) | ✅ live-verified again on Windows 2026-11-15 (Hari's account: 18 courses, 238 assignments, on Today + in chat) |
| Calendar (S25): approve a proposed study session → it appears in the downloadable calendar (.ics) | ✅ re-verified live 2026-11-15 (Add → feed has the session at the right time) |
| UMass-themed interface (S35): official maroon/black palette, serif headings, phone + laptop layouts, light + dark | ✅ 2026-11-15 |
| Piazza posts (S17): read-only connector + **Connect Piazza** in Settings/onboarding | ✅ **live-verified with a real account** (2026-11-15): login window → posts imported → shown on the course page → cited by the chat |
| Submitted work never shows as Overdue (Canvas + Gradescope submission state, SUBMITTED badge) | ✅ live-verified 2026-11-15 on a real Canvas account: Overdue 5 → 2 after one sync |
| Built-in PDF viewer: a citation's **View** opens the cited lecture PDF inside the app at the cited page | ✅ live-verified 2026-11-15 (real Canvas lecture, opened at p. 2 of 61; phone + laptop). Mobile Safari may not render PDFs inline: "Open in Canvas" is always in the viewer |
| **Sessions** (S36): every chat with the flashcards / quizzes / plans made in it; rename and delete chats (study sets stay) | ✅ verified in the browser 2026-11-15 on the real-data stack (laptop + 375 px); 7 tests |
| Post-hackathon privacy hardening (S37–S40) | Review branch only: production guards, issuer checks, browser account isolation, resumable row/file/job cleanup with old-work fences; unmerged and not a public-deployment claim |
| Removed-source retrieval (S41) | Review branch only: removed sources excluded from new search/reads; historical citations retain status; synthetic DB tests, unmerged |
| Indexing intent recovery (S44) | Review branch only: committed sources keep private encrypted work across fetch/queue failure; replay-safe delivery tested; processing retries/publication gates remain |
| Failed processing repair (S45) | Review branch only: bounded retries, safe stop categories, scoped operator/legacy recovery; S48 covers publication; external-download authorization remains |
| Source import/disconnect races (S46) | Review branch only: serialized platform imports, credential-bound jobs and transactional source/status fences;30 synthetic regressions, no new live-platform verification; S48 covers processing publication |
| Processing publication (S48) | Review branch only: stale source/intent generations cannot replace chunks/pointers/status; immutable upload attempts and atomic DB completion;35 synthetic regressions; S49 handles download grant fencing |
| Download credentials (S49) | Separate review branch: captured grant/checkpointed GETs and guarded publication;22 synthetic cases plus before/after local dev checks; no fresh live-platform validation |
| Embedding contract (S50) | Separate review branch: explicit provider identity and malformed-output guards before upload/SQL;24 new cases; S51 handles persisted/query provenance and backfill remains pending |
| Vector provenance (S51) | Separate review branch: only matching known query/index spaces produce vector candidates; lexical legacy evidence retained;21 cases, consented backfill/cutover still pending |
| Backfill review (S52) | Separate review branch: bounded read-only metadata preview of missing/mismatched embeddings; no private text/model calls, no rebuild or cutover yet |
| Approved staging (S53) | Merged baseline: exact-preview approval prepares encrypted vectors with validated zero-call replay;45 new cases and actual local Storage smoke; live cutover still pending |
| Pilot workspace access (S54) | Implemented/tested on review branch: exact Auth UUID grants, drained revocation and privacy cleanup;29 new cases and actual synthetic HTTP/feed proof. Google configuration/setup UX remain separate |
| Echo360 lecture recordings (S15) | ⬜ stretch; hidden in the app (no connector) |
| _everything else_ | ⬜ in progress, see [specs](../specs/README.md) |
