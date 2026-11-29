-- S51: unknown historical vectors remain unverified. No default or backfill.
alter table public.chunks add column embedding_fingerprint text;
