"""S54 private workspace eligibility and drained operator changes.

Session pooling only. Lock order: workspace -> account -> existing source/parent/intent.
Privacy cleanup deliberately never enters this gate.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from typing import Any
from uuid import UUID

from psycopg import AsyncConnection
from psycopg.pq import TransactionStatus

from app.core.errors import AppError
from app.core.settings import get_settings


def unavailable() -> AppError:
    return AppError(
        "internal", "We can't check workspace access right now. Try again.", 503, retryable=True
    )


def denied() -> AppError:
    return AppError("access_denied", "This account isn't on the pilot list yet.", 403)


@asynccontextmanager
async def _lock(conn: AsyncConnection[Any], user_id: UUID, *, shared: bool) -> AsyncIterator[None]:
    key = f"workspace-access:{user_id}"
    suffix = "_shared" if shared else ""
    try:
        row = await (
            await conn.execute(
                f"select pg_try_advisory_lock{suffix}(hashtextextended(%s,0)) as locked", (key,)
            )
        ).fetchone()
    except BaseException as error:
        with suppress(BaseException):
            await conn.close()  # acquisition may have succeeded before cancellation/response loss
        if isinstance(error, Exception):
            raise unavailable() from None
        raise
    if not row or not row["locked"]:
        if shared:
            raise unavailable()
        raise AppError("conflict", "Workspace work is still active. Retry after it finishes.", 409)
    primary: BaseException | None = None
    try:
        yield
    except BaseException as error:
        primary = error
        raise
    finally:
        if not conn.closed:
            try:
                await conn.execute(
                    f"select pg_advisory_unlock{suffix}(hashtextextended(%s,0))", (key,)
                )
            except BaseException as error:
                with suppress(BaseException):
                    await conn.close()
                if primary is None:
                    if not isinstance(error, Exception):
                        raise
                    raise unavailable() from None


@asynccontextmanager
async def workspace_work(conn: AsyncConnection[Any], user_id: UUID) -> AsyncIterator[None]:
    if get_settings().workspace_access_policy == "open":
        yield
        return
    async with _lock(conn, user_id, shared=True):
        try:
            row = await (
                await conn.execute(
                    "select state from workspace_access where user_id=%s", (user_id,)
                )
            ).fetchone()
        except Exception:
            raise unavailable() from None
        if not row or row["state"] != "active":
            raise denied()
        yield


async def set_access(conn: AsyncConnection[Any], user_id: UUID, action: str) -> str:
    """Operator-only fresh connection; never upgrade a caller's existing advisory locks."""
    if action not in {"grant", "revoke"}:
        raise AppError("validation_error", "Choose grant or revoke.", 422)
    if not conn.autocommit or conn.info.transaction_status != TransactionStatus.IDLE:
        raise AppError("conflict", "Use a fresh idle operator connection.", 409)
    try:
        row = await (
            await conn.execute(
                "select exists(select 1 from pg_locks where pid=pg_backend_pid() "
                "and locktype='advisory') as locked"
            )
        ).fetchone()
        if not row or row["locked"]:
            raise AppError("conflict", "Use a fresh operator connection without locks.", 409)
        invited = get_settings().workspace_access_policy == "invited"
        async with _admin_gate(conn, user_id, invited):
            async with conn.transaction():
                exists = await (
                    await conn.execute("select id from auth.users where id=%s", (user_id,))
                ).fetchone()
                if not exists:
                    raise AppError("not_found", "Account not found.", 404)
                await conn.execute(
                    "insert into workspace_access(user_id,state) values(%s,%s) "
                    "on conflict(user_id) do update set state=excluded.state,updated_at=now()",
                    (user_id, "active" if action == "grant" else "revoked"),
                )
        return "enforced" if invited else "stored"
    except AppError:
        raise
    except Exception:
        raise unavailable() from None


@asynccontextmanager
async def _admin_gate(
    conn: AsyncConnection[Any], user_id: UUID, invited: bool
) -> AsyncIterator[None]:
    if invited:
        async with _lock(conn, user_id, shared=False):
            yield
    else:
        yield
