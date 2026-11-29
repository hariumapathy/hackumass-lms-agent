# Download grant fencing — S49

Feature branch: `codex/s49-download-grants`, based on foundation `dbbade0`. Review as a stacked
PR into `codex/post-hackathon-implementation`; main stays unchanged.

## Behavior

Source capture receives the connection/secret revision already validated and row-locked by S46.
Download intents persist that pair. The worker requires the expected owned intent binding and
compares an atomically loaded credential pair before decrypting it. Missing, disconnected,
replaced, ABA-recreated or legacy-unbound grants cannot use a replacement token or fall back to
an unsigned download. Unsupported external download platforms remain unavailable.

Cached inline text, transcript cues and posts do not require a live platform connection. Existing
stored-file reads remain governed by their owner-scoped application authorization.

Each GET redirect hop rechecks source/intent/grant eligibility. Authorization is sent only to the
configured Canvas origin (scheme, normalized host and effective port). It is permanently dropped
for a chain after crossing origins, even on a redirect back. Initial signed CDN URLs receive no
Canvas bearer. Redirects are bounded to10, and existing50MB/download-status limits remain.
No automatic client redirects bypass the checks. URL-embedded credentials/non-HTTP schemes
are rejected. This is not a full SSRF/DNS/private-IP policy.

An already-admitted/in-flight request may finish; there is no claim that a remote request can be
recalled. Completion and final publication recheck access. Publication locks connection → secret
→ parent → intent, so disconnect/replacement prevents later result publication without holding
row locks across network/embedding/Storage calls. A superseded download stops with the bounded
source-access category without poisoning a replacement connection.

## Rollout and recovery

1. Drain old API writers/workers, apply additive0008 after0001–0007, deploy matching code.
   The two nullable UUIDs have a paired-null constraint and intentionally retain IDs after
   disconnect. No FK cascade reconnects them to replacement credentials. No imports/files reset.
2. Existing download references are unbound and fail closed. Refresh classes to record a fresh
   reference/grant together. A fresh observation rotates pending intent revision/delivery state;
   an old queued envelope cannot silently adopt it. Cached work remains usable.
3. Configuration/permanent/processing-exhausted stops retain their old binding and budget during
   routine observation. Apply the existing authorized recovery/source-change trigger, then refresh
   again. This deliberate two-step recovery does not reopen stopped work. Source-auth recovery
   may accept a genuinely fresh observed reference/grant under S45's rules.
4. Use direct/session-pooled PostgreSQL. Pause workers for shared local DB fixtures; restart only
   after checks. Never print configuration, credential headers, signed links or response bodies.

The local workflow checks actual dev browser screens before/after, API health/unauthenticated
responses, and an ephemeral synthetic authenticated user/course through the running API. It does
not establish real Canvas/institutional availability or reverify a person's platform account.

## Remaining gates

Full SSRF/download/parser isolation, orphan objects, active stale-worker recovery, embedding
provenance, deployment/backup drills and the product/integration/UI stages remain separate work.
Do not enable old workers as rollback: drain and roll forward with grant-aware code. Preserve
deletion/revocation state and immutable stored generations.
