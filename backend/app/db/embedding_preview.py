"""S52 advisory-only, bounded metadata preview. No embedding or mutation path."""

import hashlib
import json
from dataclasses import asdict, dataclass
from typing import Any
from uuid import UUID

from psycopg import AsyncConnection
from psycopg.pq import TransactionStatus

from app.core.embeddings import EMBEDDING_DIM, EmbeddingIdentity
from app.core.errors import AppError
from app.db.deletion import generation, user_work


class PreviewError(RuntimeError):
    """Safe operator failure; CLI never prints underlying SQL or parameters."""


@dataclass(frozen=True)
class PreviewLimits:
    max_chunks: int = 100
    max_bytes: int = 1048576

    def __post_init__(self) -> None:
        if (
            type(self.max_chunks) is not int
            or not 1 <= self.max_chunks <= 500
            or type(self.max_bytes) is not int
            or not 1 <= self.max_bytes <= 10485760
        ):
            raise PreviewError("Preview limits are outside the supported range.")


async def _candidates(
    conn: AsyncConnection[Any],
    user_id: UUID,
    fingerprint: str,
    course_id: UUID | None,
    limits: PreviewLimits,
) -> list[dict[str, Any]]:
    rows = await (
        await conn.execute(
            """
        select ch.id as chunk_id, ch.course_id,
            case when ch.material_id is not null then 'material' else 'post' end as parent_type,
            coalesce(ch.material_id,ch.post_id) as parent_id,
            coalesce(m.source_revision,p.source_revision) as source_revision,
            coalesce(m.content_hash,p.content_hash) as source_hash,
            coalesce(m.status,p.status)::text as source_status,
            m.version as parent_version, ch.material_version,
            m.processing_status::text as processing_status,
            ch.embedding_fingerprint as current_fingerprint,
            encode(extensions.digest(convert_to(ch.text,'UTF8'),'sha256'),'hex') as text_sha256,
            octet_length(convert_to(ch.text,'UTF8')) as text_bytes,
            i.id as intent_id, i.revision as intent_revision,
            i.attempts, i.blocked_reason
        from chunks ch
        join courses c on c.id=ch.course_id and c.user_id=ch.user_id
        left join materials m on m.id=ch.material_id and m.user_id=ch.user_id
            and m.course_id=ch.course_id
        left join posts p on p.id=ch.post_id and p.user_id=ch.user_id
            and p.course_id=ch.course_id
        left join processing_intents i on i.user_id=ch.user_id
            and (i.material_id=m.id or i.post_id=p.id)
        where ch.user_id=%s and ch.is_current
            and coalesce(m.status,p.status) <> 'removed'
            and ch.embedding_fingerprint is distinct from %s
            and (%s::uuid is null or ch.course_id=%s)
        order by ch.id limit %s
        """,
            (user_id, fingerprint, course_id, course_id, limits.max_chunks + 1),
        )
    ).fetchall()
    return [dict(row) for row in rows]


def _jsonable(value: Any) -> Any:
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, dict):
        return {k: _jsonable(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_jsonable(v) for v in value]
    return value


async def build_preview(
    conn: AsyncConnection[Any],
    user_id: UUID,
    target: EmbeddingIdentity,
    *,
    course_id: UUID | None = None,
    limits: PreviewLimits = PreviewLimits(),
) -> dict[str, Any]:
    """Dedicated autocommit connection only. Result is never consent to execute."""
    if not conn.autocommit or conn.info.transaction_status != TransactionStatus.IDLE:
        raise PreviewError("Preview requires a fresh idle autocommit connection.")
    if target.dimensions != EMBEDDING_DIM:
        raise PreviewError("Preview target dimensions are unsupported.")
    try:
        async with user_work(conn, user_id) as start_generation:
            async with conn.transaction():
                await conn.execute("set transaction isolation level repeatable read read only")
                await conn.execute("set local statement_timeout='5s'")
                owner = await (
                    await conn.execute(
                        "select id from auth.users where id=%s",
                        (user_id,),
                    )
                ).fetchone()
                if not owner:
                    raise PreviewError("Preview owner or course is unavailable.")
                if course_id is not None:
                    course = await (
                        await conn.execute(
                            "select id from courses where user_id=%s and id=%s",
                            (user_id, course_id),
                        )
                    ).fetchone()
                    if not course:
                        raise PreviewError("Preview owner or course is unavailable.")
                snap_generation = await generation(conn, user_id)
                stamp = await (
                    await conn.execute(
                        "select transaction_timestamp() as snapshot_at",
                    )
                ).fetchone()
                assert stamp is not None
                candidates = await _candidates(conn, user_id, target.fingerprint, course_id, limits)
                total_bytes = sum(row["text_bytes"] for row in candidates)
                if len(candidates) > limits.max_chunks or total_bytes > limits.max_bytes:
                    raise PreviewError("Preview exceeds limits; narrow the course or raise limits.")
            # This read must be outside repeatable-read: deletion can mark pending while a
            # shared work barrier is held. Preview never grants authority against later changes.
            if (
                await generation(conn, user_id) != snap_generation
                or snap_generation != start_generation
            ):
                raise PreviewError("Account data changed; request a new preview.")
            snapshot = _jsonable(
                {
                    "version": 1,
                    "advisory_only": True,
                    "execution_supported": False,
                    "user_id": user_id,
                    "course_id": course_id,
                    "limits": asdict(limits),
                    "target": asdict(target),
                    "target_fingerprint": target.fingerprint,
                    "account_generation": snap_generation,
                    "candidates": candidates,
                    "candidate_count": len(candidates),
                    "text_bytes": total_bytes,
                }
            )
            canonical = json.dumps(snapshot, sort_keys=True, separators=(",", ":"))
            return {
                **snapshot,
                "plan_digest": "preview-v1:" + hashlib.sha256(canonical.encode()).hexdigest(),
                "snapshot_at": stamp["snapshot_at"].isoformat(),
            }
    except AppError:
        raise PreviewError("Account data is unavailable; retry after account cleanup.") from None
