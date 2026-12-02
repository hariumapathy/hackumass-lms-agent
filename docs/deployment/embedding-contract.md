# Embedding contract — S50

Branch: `codex/s50-embedding-contract`, stacked on S49. This is an RS07 foundation, **not**
persisted provenance enforcement or a completed embedding migration.

Fake and Gemini providers expose frozen public metadata: provider, effective model/algorithm,
endpoint adapter, dimensions, omitted/default task policy and normalization version. Canonical
serialization gives a stable fingerprint. Keys, clients, retry settings and student text never
appear in the descriptor. Gemini request settings/provider remain unchanged.

Provider responses require exact input/output count. All indices must be present valid integers
covering the input range, or all absent for the existing ordered Gemini-compatible response.
Mixed/duplicate/boolean/invalid indices are rejected instead of silently assigning wrong vectors.
Vectors must have1536 numeric, finite components; boolean, zero and malformed values fail safely.
Stable `math.hypot` normalization handles small finite magnitudes; overflowing norms are rejected.

Processors validate each batch before extending the result or uploading a candidate. A count
deficit in one batch cannot shift associations into the next. Final pgvector serialization checks
normalized shape again. A failed contract becomes the existing safe configuration stop and leaves
published evidence intact. Follow the existing explicit operator resume after fixing the provider;
do not blindly loop through the same invalid output.

Query embedding count, validation and serialization are inside the existing text-search fallback.
A broken query provider therefore cannot disable lexical search or log private query/response text.

No migration or automatic re-embedding occurs in this feature. Existing vectors have no proven
identity merely because the current provider now exposes a descriptor. S51 now persists fingerprints and binds query/unchanged-content decisions on its dependent
review branch. A separately approved backfill/cutover is still required; unknown legacy vectors
must not be guessed to be Gemini or fake. Until that migration is verified, RS07
remains a launch gate. This change makes no claims about semantic answer quality or provider cost.
