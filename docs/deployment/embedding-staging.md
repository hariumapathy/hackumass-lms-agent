# Approved embedding staging (S53)

Operator-only preparation on its review branch. This feature does not change the live search
index, old citations or processing stops. It does not complete RS07 or make the app student-ready.

## Review and stage

1. Use the [S52 preview](embedding-backfill-preview.md) for one account and optional course. Review
   the target, exact count/byte scope and current evidence. Keep the preview private.
2. Only with authority/consent to send that content to the named embedding provider, run the stage
   command with the exact digest and identical scope/bounds. Example from `backend/`:

```sh
uv run app embedding-backfill-stage --user-id <UUID> --target-provider gemini \
  --expected-preview-digest 'preview-v1:<64 hex digits>' --approve-embedding-spend \
  --max-chunks 100 --max-bytes 1048576
```

Add the same `--course-id <UUID>` to preview and stage when narrowing scope. No unattended
re-embedding of imported students' content. The explicit operator flag is not a substitute for
student consent, a retention policy or permissions to process course material.

3. CLI requires the ignored database configuration, selected provider key, existing Fernet key and
   private Storage credentials. Never paste secrets into command arguments/chat. Do not replace an
   existing encryption key: staged objects and saved connection credentials depend on it.
4. Successful JSON is metadata-only: digest, counts, reused flag and private stage object path.
   Keep it private. There is no apply/publication command in S53.

## What is saved

A Fernet-authenticated encrypted envelope lives under
`users/{owner}/embedding-staging/v1/{digest-suffix}/stage.fernet` in private materials Storage.
It contains the approved preview, captured target descriptor and vectors keyed by existing chunk
IDs, with no raw text/source URLs/credentials. The public adapter endpoint in target metadata is
intentional. Existing account clear-data recursively deletes this prefix under its work barrier.
There are no schema changes, queues, new dependencies, local manifest files or public endpoints.

Live rows, current flags, fingerprints, versions and historical citation IDs are not changed.
A future cutover must revalidate source/chunk/account/target evidence and preserve atomicity and
rollback; an encrypted artifact is not authority to publish.

## Bounds and recovery

S52 input caps apply: default100 chunks/1MiB, hard500/10MiB. Provider batches contain at most100
texts; automatic provider retries are disabled. External work has a175s budget plus at most5s
cleanup; connection/setup/lock release are outside it, with CLI connection and each database
statement separately limited to5s. Ciphertext is
capped at32MiB when produced/read. These are input/call bounds, not an exact tokenizer or dollar
budget. Already-admitted remote calls may still complete/charge if a later source change or
cancellation stops the local operation.

Same-plan work is serialized with a nonblocking session lock. A concurrent attempt returns busy;
retry deliberately after the first completes. A completed, verified stage is reused without a
provider call, after fresh source/deletion checks. Corrupt/wrong-key/foreign/mismatched cache data
fails closed and is not silently overwritten. Diagnose privately rather than repeatedly spending.

Failed in-flight work may require provider calls again on an explicitly approved retry. If upload
was attempted, stale/error/canceled work attempts bounded cleanup of only its exact generated
prefix. A definite non-upsert409 conflict never cleans up the existing object. Cleanup failure or a
remote ambiguous upload can leave an unconfirmed object; the failed invocation reports no
success. A later exact fresh replay can validate a complete artifact without spending again.
This feature does not claim general orphan reconciliation. Clear-data purges the owner prefix. A source can
change immediately after success, so stage availability never implies future cutover eligibility.

Verification uses new synthetic users, fake vectors and mocked HTTP/Storage only. No configured
Gemini call on retained coursework is part of this implementation's tests.

## Verified checkpoint

45 new cases, full887 backend/1 optional Storage skip,102 frontend/6 browser and static checks
passed locally. Actual local Storage synthetic stage/replay/clear-data also passed without paid
providers. See [S53 handoff](../handoff/s53-embedding-staging.md) for exact evidence and next work.
