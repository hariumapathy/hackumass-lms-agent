# Index provenance enforcement — S51

Branch `codex/s51-index-provenance`, stacked on verified S50. Implemented/verified on the review branch; see S51 evidence. Backfill/public-launch gates remain.

## Identity rules

Only vectors actually generated under a captured, stable S50 provider identity receive that
fingerprint. A late lookup of current settings must never label an earlier vector. Processing
and seed writers both enforce this rule; source/query text, credentials and clients stay out
of metadata.

The nullable chunk fingerprint has no guessed default/backfill. Old/raw rows remain NULL and
cannot participate as semantic vector candidates. A query needs its own validated vector and
captured fingerprint; wrong/unknown/missing identity cannot become a wildcard. Owner, source
presence and citation boundaries remain unchanged. Eligible lexical evidence remains usable
regardless of vector identity.

Same text alone does not justify reusing embeddings. On that unchanged-content path, unknown/mixed/wrong current fingerprints
stop safely, preserving old chunks/IDs/bytes and avoiding paid re-embedding or relabeling. Only
matching known identity permits unchanged reuse. This safety cut does not reopen completed
intents merely because settings changed; backfill is a separate explicit operation.

## Rollout

1. Drain older API/query/worker processes and apply additive0009 after0001–0008. Keep imports,
   file pointers and historical chunk IDs; do not stamp legacy vectors using today's provider.
2. Deploy matching writers/readers. New genuine source processing can write known vectors;
   query vector candidates must match the captured fingerprint before candidate limits. Text
   search remains the safe fallback for unverified legacy data.
3. Verify synthetic identity/owner/removal/citation cases, stable writer/query identity and seed
   generation. Pause workers before shared local DB fixtures.
4. Plan backfill/cutover separately, including consent/spend controls, provenance evidence,
   preservation of citations, validation and rollback. Never run reset/seed on retained imports.

## Limits

No automatic provider change, private-data re-embedding or semantic-quality guarantee. Filtered
HNSW recall/performance is unmeasured; no new index/database service is claimed. Nullable legacy
identity intentionally reduces semantic coverage until an approved backfill. This is not full
RS07 closure or a claim that all existing files are searchable under the current provider.

Rollback must not restore unsafe vector-space comparisons: drain readers/writers and roll
forward to corrected identity-aware code. Preserve revocations, source generations and citation
history. See the S50 contract and S48/S49 publication/download runbooks for their separate fences.
