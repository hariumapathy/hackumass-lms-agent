# Embedding backfill preview (S52)

Operator review only, available on its separate unmerged feature branch. This is not a student
setup step, an authorization to process private content, or an apply/cutover operation.

## Run

From `backend/`, using a direct/session-pooled database connection and an explicit existing
account UUID (and optional owned course UUID):

```sh
uv run app embedding-backfill-preview --user-id <UUID> --target-provider gemini
uv run app embedding-backfill-preview --user-id <UUID> --course-id <UUID> \
  --target-provider gemini --max-chunks 100 --max-bytes 1048576
```

No model key is used by preview. Deployment Settings validation still applies: this command is
not a bypass for unsafe production configuration. `fake` is a test target only. The target is the
adapter's default public descriptor, not evidence about any old vector or a runtime customization.
The actual adapter endpoint URL is intentional public metadata; source/student URLs are absent.

JSON goes to stdout only after every check succeeds. It contains private account/course/chunk IDs,
source hashes/revisions, text hashes/byte sizes, processing-stop metadata and target descriptor.
No course text, vectors, titles, source links, secrets or SQL diagnostics are printed. Do not
commit the output or paste it into public issues. If saving, use a protected destination and
permissions (for example `umask 077`); there is no built-in file writer.

Defaults:100 chunks/1MiB text bytes; hard limits500/10MiB. A count or byte overflow fails the
whole preview with no partial JSON. Narrow the course scope or raise the bounds within the caps.
There is no whole-account count, tokenizer estimate or dollar-cost estimate. Empty owned scopes
are valid. Missing/foreign scopes and pending cleanup fail. Failure gives a fixed safe operator
message; check the scope/limits and database connectivity privately.

## Meaning and limits

One read-only repeatable-read snapshot supplies owner/course-consistent current live candidates
with missing/different fingerprints. Matching fingerprints are omitted. Changed sources and
failed/stopped processors may appear: this is a review inventory, not execution eligibility.
Intent budgets and stops are reported without modifying them. Canonical plan digest covers all
selected evidence, scope, target and limits; only snapshot time is excluded. It is an unsigned
comparison aid, not a capability, consent receipt or replay-safe apply manifest.

The account work barrier holds through a fresh post-snapshot deletion-generation check. CLI reads
have5s statement and connection timeouts. A later source edit/deletion can immediately stale the
result. A future execution feature must revalidate current account/source/chunk evidence and
identity, enforce explicit consent/spend bounds, stage vectors, atomically cut over and preserve
historical citations/rollback. S52 neither re-embeds nor changes semantic search coverage. Legacy
lexical evidence remains usable under S51. There is no migration, network call, job or Storage
operation in this feature.

See [S52 spec](../specs/S52-backfill-preview.md), [S51 rollout](index-provenance.md) and the current
[handoff](../handoff/s52-backfill-preview.md).
