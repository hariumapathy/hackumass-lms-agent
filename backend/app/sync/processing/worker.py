"""Worker glue for the `process_material` / `process_post` jobs: credentials, storage, embeddings.

Only the worker decrypts secrets. Canvas downloads use `Authorization: Bearer <token>`; other
platforms' files are handled by their connectors (transcripts arrive as cues, no download).
"""

import logging
from typing import Any
from uuid import UUID

from psycopg import AsyncConnection

from app.connectors.base import SourceSuperseded
from app.core.crypto import decrypt, get_fernet
from app.core.embeddings import get_embeddings
from app.core.settings import get_settings
from app.sync.access import require_current, stored_credentials
from app.sync.processing.failures import ProcessingFailure
from app.sync.processing.process import MaterialSource, process_material, process_post
from app.sync.processing.publication import ProcessingSuperseded, expected_download, publication
from app.sync.processing.storage import StorageError, get_storage, http_downloader

log = logging.getLogger("app.sync.processing")


async def run_process_material(
    conn: AsyncConnection[Any], user_id: UUID, material_id: UUID, source: dict[str, Any] | None
) -> str:
    cur = await conn.execute(
        "select platform from materials where user_id = %s and id = %s", (user_id, material_id)
    )
    row = await cur.fetchone()
    if row is None:
        return "missing"
    src = MaterialSource.model_validate(source or {})
    uses_download = src.download is not None and not src.cues
    try:
        storage = get_storage()
    except StorageError:
        if uses_download:
            raise ProcessingFailure("configuration", "storage_configuration") from None
        storage = None  # inline text/transcripts have no binary original to upload
    token = None
    checkpoint = None
    download_grant = None
    if uses_download:
        work = expected_download(user_id, material_id)
        download_grant = work.download_grant

        async def check() -> None:
            try:
                async with publication(conn, work):
                    pass
            except SourceSuperseded:
                raise ProcessingFailure("source_auth", "download_connection_changed") from None

        checkpoint = check
        try:
            await check()
            stored = await stored_credentials(conn, user_id, "canvas")
            if stored.grant != work.download_grant:
                raise SourceSuperseded()
            token = decrypt(stored.ciphertext, get_fernet())
        except SourceSuperseded:
            raise ProcessingFailure("source_auth", "download_connection_changed") from None
        except ProcessingSuperseded:
            return "superseded"
    result = await process_material(
        conn,
        user_id,
        material_id,
        source=src,
        embeddings=get_embeddings(max_retries=0),
        downloader=http_downloader(
            token, checkpoint=checkpoint, credential_origin=get_settings().canvas_base_url
        )
        if uses_download
        else None,
        storage=storage,
    )
    if result == "superseded" and download_grant is not None:
        # Preserve the source/auth stop category when a publication guard rejected revoked access.
        try:
            await require_current(conn, user_id, "canvas", download_grant)
        except SourceSuperseded:
            raise ProcessingFailure("source_auth", "download_connection_changed") from None
    return result


async def run_process_post(conn: AsyncConnection[Any], user_id: UUID, post_id: UUID) -> str:
    from app.sync.processing.failures import classify

    try:
        return await process_post(conn, user_id, post_id, embeddings=get_embeddings(max_retries=0))
    except Exception as error:
        raise classify(error) from None
