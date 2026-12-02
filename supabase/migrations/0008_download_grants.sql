-- S49: origin of an external download reference; NULL never adopts today's credentials.
alter table public.processing_intents
    add column download_connection_id uuid,
    add column download_secret_revision uuid,
    add constraint processing_download_grant_pair check
        ((download_connection_id is null) = (download_secret_revision is null));
-- Existing references are intentionally unbound until a trusted source observation.
-- Cached text/posts remain usable, and completed imports/chunks/files are preserved.
