"""S53 consented private staging only. Nothing here publishes vectors to live chunks."""

import asyncio
import hashlib
import json
import re
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager, suppress
from dataclasses import asdict
from typing import Any, Protocol
from uuid import UUID

import httpx
from cryptography.fernet import Fernet
from psycopg import AsyncConnection
from psycopg.pq import TransactionStatus

from app.core.embeddings import (
    BATCH_SIZE,
    EmbeddingIdentity,
    EmbeddingProvider,
    require_identity,
    validate_vectors,
)
from app.db.deletion import generation, user_work
from app.db.embedding_preview import PreviewLimits, _candidates, _jsonable, build_preview
from app.sync.processing.storage import StorageError, SupabaseStorage, get_storage

MAX_ARTIFACT_BYTES = 32 * 1024 * 1024
WORK_TIMEOUT_SECONDS = 175
CLEANUP_TIMEOUT_SECONDS = 5
DIGEST = re.compile(r"preview-v1:[0-9a-f]{64}\Z")
DEFAULT_LIMITS = PreviewLimits()


class StagingError(RuntimeError):
    """Content-free operator error; never preserve remote or private response text."""


class StagingStorage(Protocol):
    async def download(self, path: str) -> bytes | None: ...
    async def upload(self, path: str, data: bytes, content_type: str) -> None: ...
    async def delete_prefix(self, prefix: str) -> int: ...


class BoundedStagingStorage:
    """Strict staging-only reads; existing file-viewer download semantics are unchanged."""

    def __init__(self, storage: SupabaseStorage):
        self.storage = storage

    async def upload(self, path: str, data: bytes, content_type: str) -> None:
        for attempt in range(2):
            response = await self.storage._request(
                "POST",
                f"/object/{self.storage.bucket}/{path}",
                content=data,
                follow_redirects=False,
                headers={"Content-Type": content_type, "x-upsert": "false"},
            )
            if attempt == 0 and self.storage._bucket_missing(response):
                await self.storage.ensure_bucket()
                continue
            if not 200 <= response.status_code < 300:
                try:
                    payload = response.json()
                except ValueError:
                    payload = None
                semantic_conflict = (
                    response.status_code == 400
                    and isinstance(payload, dict)
                    and str(payload.get("statusCode")) == "409"
                    and payload.get("error") == "Duplicate"
                )
                raise StorageError(
                    "Staged artifact upload failed.",
                    status_code=409 if semantic_conflict else response.status_code,
                )
            return

    async def delete_prefix(self, prefix: str) -> int:
        return await self.storage.delete_prefix(prefix)

    async def download(self, path: str) -> bytes | None:
        own = self.storage._client is None
        client = self.storage._client or httpx.AsyncClient(timeout=60)
        try:
            async with client.stream(
                "GET",
                f"{self.storage.base}/object/{self.storage.bucket}/{path}",
                headers=self.storage.headers,
                follow_redirects=False,
            ) as response:
                length = response.headers.get("content-length")
                if length is not None and not 0 <= int(length) <= MAX_ARTIFACT_BYTES:
                    raise StorageError("Staged artifact exceeds supported size.")
                body = bytearray()
                async for part in response.aiter_bytes():
                    if len(body) + len(part) > MAX_ARTIFACT_BYTES:
                        raise StorageError("Staged artifact exceeds supported size.")
                    body.extend(part)
                if response.status_code in {400, 404}:
                    try:
                        payload = json.loads(body)
                    except ValueError:
                        payload = None
                    if isinstance(payload, dict) and payload.get("message") in {
                        "Object not found",
                        "Bucket not found",
                    }:
                        return None
                if not 200 <= response.status_code < 300:
                    raise StorageError("Staged artifact could not be read.")
                return bytes(body)
        finally:
            if own:
                await client.aclose()


def get_staging_storage() -> StagingStorage:
    return BoundedStagingStorage(get_storage())


@asynccontextmanager
async def _plan_lock(conn: AsyncConnection[Any], key: str) -> AsyncIterator[None]:
    try:
        row = await (
            await conn.execute(
                "select pg_try_advisory_lock(hashtextextended(%s,0)) as locked", (key,)
            )
        ).fetchone()
    except BaseException:
        await conn.close()
        raise
    if not row or not row["locked"]:
        raise StagingError("This staging plan is already running.")
    try:
        yield
    finally:
        if not conn.closed:
            try:
                await conn.execute("select pg_advisory_unlock(hashtextextended(%s,0))", (key,))
            except BaseException:
                await conn.close()
                raise


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _approved_metadata(preview: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in preview.items() if k != "snapshot_at"}


async def _texts(
    conn: AsyncConnection[Any],
    user_id: UUID,
    target: EmbeddingIdentity,
    preview: dict[str, Any],
    course_id: UUID | None,
    limits: PreviewLimits,
) -> list[str]:
    async with conn.transaction():
        await conn.execute("set transaction isolation level repeatable read read only")
        await conn.execute("set local statement_timeout='5s'")
        metadata = _jsonable(
            await _candidates(conn, user_id, target.fingerprint, course_id, limits)
        )
        if _canonical(metadata) != _canonical(preview["candidates"]) or (
            await generation(conn, user_id) != preview["account_generation"]
        ):
            raise StagingError("The approved preview changed.")
        ids = [row["chunk_id"] for row in metadata]
        rows = await (
            await conn.execute(
                "select id,text from chunks where user_id=%s and id=any(%s) order by id",
                (user_id, ids),
            )
        ).fetchall()
        if [row["id"] for row in rows] != ids:
            raise StagingError("The approved preview changed.")
        for row, meta in zip(rows, metadata, strict=True):
            raw = row["text"].encode("utf-8")
            if (
                len(raw) != meta["text_bytes"]
                or hashlib.sha256(raw).hexdigest() != meta["text_sha256"]
            ):
                raise StagingError("The approved preview changed.")
        return [row["text"] for row in rows]


def _decode(
    ciphertext: bytes, fernet: Fernet, preview: dict[str, Any], target: EmbeddingIdentity
) -> None:
    if len(ciphertext) > MAX_ARTIFACT_BYTES:
        raise StagingError("Staged artifact exceeds supported size.")

    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise StagingError("Staged artifact is invalid.")
            result[key] = value
        return result

    envelope = json.loads(fernet.decrypt(ciphertext), object_pairs_hook=unique)
    if (
        not isinstance(envelope, dict)
        or set(envelope) != {"version", "preview", "target", "target_fingerprint", "vectors"}
        or type(envelope["version"]) is not int
        or envelope["version"] != 1
        or _canonical(envelope["preview"]) != _canonical(_approved_metadata(preview))
        or _canonical(envelope["target"]) != _canonical(asdict(target))
        or envelope["target_fingerprint"] != target.fingerprint
    ):
        raise StagingError("Staged artifact is invalid.")
    entries = envelope["vectors"]
    if (
        not isinstance(entries, list)
        or any(
            not isinstance(entry, dict)
            or set(entry) != {"chunk_id", "vector"}
            or type(entry["chunk_id"]) is not int
            for entry in entries
        )
        or [entry["chunk_id"] for entry in entries]
        != [row["chunk_id"] for row in preview["candidates"]]
    ):
        raise StagingError("Staged artifact is invalid.")
    validate_vectors([entry["vector"] for entry in entries], len(preview["candidates"]))


async def stage_embeddings(
    conn: AsyncConnection[Any],
    user_id: UUID,
    target: EmbeddingIdentity,
    *,
    expected_digest: str,
    approved: bool,
    provider_factory: Callable[[], EmbeddingProvider],
    storage: StagingStorage,
    fernet: Fernet,
    course_id: UUID | None = None,
    limits: PreviewLimits = DEFAULT_LIMITS,
) -> dict[str, Any]:
    """One explicitly approved plan. Never mutates live DB rows or authorizes cutover."""
    if (
        approved is not True
        or not isinstance(expected_digest, str)
        or not DIGEST.fullmatch(expected_digest)
    ):
        raise StagingError("Explicit approval and a valid preview digest are required.")
    if not conn.autocommit or conn.info.transaction_status != TransactionStatus.IDLE:
        raise StagingError("Staging requires an idle autocommit connection.")
    prefix = f"users/{user_id}/embedding-staging/v1/{expected_digest.removeprefix('preview-v1:')}"
    path = prefix + "/stage.fernet"
    attempted_upload = False
    try:
        async with (
            user_work(conn, user_id),
            _plan_lock(conn, f"embedding-stage:{user_id}:{expected_digest}"),
        ):

            async def fresh() -> dict[str, Any]:
                preview = await build_preview(
                    conn, user_id, target, course_id=course_id, limits=limits
                )
                if preview["plan_digest"] != expected_digest:
                    raise StagingError("The approved preview changed.")
                return preview

            try:
                async with asyncio.timeout(WORK_TIMEOUT_SECONDS):
                    preview = await fresh()

                    def result(reused: bool) -> dict[str, Any]:
                        return {
                            "staged": True,
                            "reused": reused,
                            "chunk_count": preview["candidate_count"],
                            "preview_digest": expected_digest,
                            "stage_path": path if preview["candidate_count"] else None,
                        }

                    if not preview["candidate_count"]:
                        return result(False)
                    cached = await storage.download(path)
                    await fresh()
                    if cached is not None:
                        _decode(cached, fernet, preview, target)
                        return result(True)
                    texts = await _texts(conn, user_id, target, preview, course_id, limits)
                    await fresh()
                    provider = provider_factory()
                    require_identity(provider, target)
                    vectors = []
                    for index in range(0, len(texts), BATCH_SIZE):
                        require_identity(provider, target)
                        await fresh()
                        require_identity(provider, target)
                        batch = texts[index : index + BATCH_SIZE]
                        output = await provider.embed(batch)
                        validate_vectors(output, len(batch))
                        # Provider-owned mutable buffers must not change an earlier batch later.
                        output = [list(vector) for vector in output]
                        require_identity(provider, target)
                        await fresh()
                        require_identity(provider, target)
                        vectors.extend(output)
                    validate_vectors(vectors, len(preview["candidates"]))
                    envelope = {
                        "version": 1,
                        "preview": _approved_metadata(preview),
                        "target": asdict(target),
                        "target_fingerprint": target.fingerprint,
                        "vectors": [
                            {"chunk_id": row["chunk_id"], "vector": vector}
                            for row, vector in zip(preview["candidates"], vectors, strict=True)
                        ],
                    }
                    ciphertext = fernet.encrypt(_canonical(envelope).encode())
                    if len(ciphertext) > MAX_ARTIFACT_BYTES:
                        raise StagingError("Staged artifact exceeds supported size.")
                    require_identity(provider, target)
                    await fresh()
                    require_identity(provider, target)
                    attempted_upload = True
                    await storage.upload(path, ciphertext, "application/octet-stream")
                    require_identity(provider, target)
                    await fresh()
                    require_identity(provider, target)
                    return result(False)
            except BaseException as error:
                # A definite non-upsert conflict did not create/own the existing object.
                conflict = isinstance(error, StorageError) and error.status_code == 409
                if attempted_upload and not conflict:
                    with suppress(BaseException):
                        await asyncio.wait_for(
                            storage.delete_prefix(prefix), CLEANUP_TIMEOUT_SECONDS
                        )
                raise
    except asyncio.CancelledError:
        raise
    except Exception:
        raise StagingError(
            "Staging unavailable; check the approved preview and configuration."
        ) from None
