"""S54 exact Auth UUID grants, privacy, shared-work drain and private table isolation."""

import asyncio
from importlib import import_module
from uuid import uuid4

import httpx
import psycopg
import pytest

from app.core.errors import AppError
from app.core.settings import get_settings
from app.db.deletion import user_work
from app.db.pool import close_pool
from app.db.repositories import calendar, profiles
from app.main import create_app
from tests.helpers import auth_header
from tests.integration.db import AsUser, conn_fixture, create_auth_user, delete_auth_user, open_conn
from tests.integration.test_s40_deletion import FakeStorage

pytestmark = pytest.mark.integration


def access():
    return import_module("app.db.workspace_access")


@pytest.fixture
async def conn():
    async for c in conn_fixture():
        yield c


@pytest.fixture
async def users(conn, monkeypatch):
    monkeypatch.setenv("WORKSPACE_ACCESS_POLICY", "invited")
    monkeypatch.setenv("DATA_SOURCE", "db")
    get_settings.cache_clear()
    users = [await create_auth_user(conn), await create_auth_user(conn)]
    yield users
    await close_pool()
    for uid in users:
        await delete_auth_user(conn, uid)


async def test_s54_t02_uninvited_api_denied_before_profile_write(conn, users):
    uid, _ = users
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app()), base_url="http://test"
    ) as client:
        for route in ["/me", "/today", "/conversations", "/models", "/calendar/feed"]:
            response = await client.get(route, headers=auth_header(uid))
            assert response.status_code == 403, response.text
            assert response.json()["error"] == {
                "code": "access_denied",
                "message": "This account isn't on the pilot list yet.",
                "retryable": False,
            }
    assert await profiles.get_profile(conn, uid) is None


async def test_s54_t03_exact_uuid_not_email_or_claims(conn, users):
    allowed, denied = users
    await access().set_access(conn, allowed, "grant")
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app()), base_url="http://test"
    ) as client:
        assert (
            await client.get("/me", headers=auth_header(allowed, email="any@example.edu"))
        ).status_code == 200
        forged = auth_header(
            denied,
            email="student@umass.edu",
            extra={
                "user_metadata": {"role": "admin", "invited": True},
                "app_metadata": {"provider": "google"},
            },
        )
        assert (await client.get("/me", headers=forged)).status_code == 403
        assert (await client.get("/me")).status_code == 401
    await access().set_access(conn, allowed, "revoke")
    with pytest.raises(AppError) as error:
        async with user_work(conn, allowed):
            pytest.fail("revoked user entered work")
    assert error.value.status == 403


async def test_s54_t04_public_feed_hides_denied_owner(conn, users):
    uid, _ = users
    token = await calendar.feed_token(conn, uid)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app()), base_url="http://test"
    ) as client:
        unknown = await client.get("/calendar/unknown.ics")
        denied = await client.get(f"/calendar/{token}.ics")
        assert denied.status_code == 404 and denied.json() == unknown.json()
        await access().set_access(conn, uid, "grant")
        assert (await client.get(f"/calendar/{token}.ics")).status_code == 200
        await access().set_access(conn, uid, "revoke")
        assert (await client.get(f"/calendar/{token}.ics")).status_code == 404


async def test_s54_t05_privacy_clear_keeps_grant_auth_delete_cascades(conn, users, monkeypatch):
    from app.sync.processing import storage

    uid, _ = users
    await access().set_access(conn, uid, "revoke")
    await profiles.ensure_profile(conn, uid, "synthetic@example.edu")
    monkeypatch.setattr(storage, "get_storage", lambda: FakeStorage())
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app()), base_url="http://test"
    ) as client:
        assert (await client.delete("/me/data", headers=auth_header(uid))).status_code == 204
    assert (
        await (
            await conn.execute("select state from workspace_access where user_id=%s", (uid,))
        ).fetchone()
    )["state"] == "revoked"
    await delete_auth_user(conn, uid)
    assert (
        await (
            await conn.execute("select * from workspace_access where user_id=%s", (uid,))
        ).fetchone()
        is None
    )


async def test_s54_t07_second_connection_work_makes_admin_busy(conn, users):
    uid, _ = users
    await access().set_access(conn, uid, "grant")
    other = await open_conn()
    try:
        async with user_work(conn, uid):
            with pytest.raises(AppError) as error:
                await access().set_access(other, uid, "revoke")
            assert error.value.status == 409
            state = await (
                await other.execute("select state from workspace_access where user_id=%s", (uid,))
            ).fetchone()
            assert state is not None and state["state"] == "active"
            with pytest.raises(AppError):
                await access().set_access(conn, uid, "revoke")
        await access().set_access(other, uid, "revoke")
        with pytest.raises(AppError) as denied:
            async with user_work(conn, uid):
                pytest.fail("revoked")
        assert denied.value.status == 403
    finally:
        await other.close()


async def test_s54_t07_open_mode_admin_is_stored_only(conn, users, monkeypatch):
    uid, _ = users
    monkeypatch.setenv("WORKSPACE_ACCESS_POLICY", "open")
    get_settings.cache_clear()
    other = await open_conn()
    try:
        async with user_work(conn, uid):
            assert await access().set_access(other, uid, "revoke") == "stored"
        async with user_work(conn, uid):
            pass
    finally:
        await other.close()


async def test_s54_t09_private_no_automatic_grants(conn, users):
    uid, _ = users
    assert (
        await (
            await conn.execute("select * from workspace_access where user_id=any(%s)", (users,))
        ).fetchall()
        == []
    )
    for role in ["authenticated", "anon"]:
        async with AsUser(conn, uid, role=role):
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                async with conn.transaction():
                    await conn.execute("select * from workspace_access")


async def test_s54_t10_admin_requires_idle_without_any_advisory_locks(conn, users):
    uid, _ = users
    async with conn.transaction():
        with pytest.raises(AppError):
            await access().set_access(conn, uid, "grant")
    await conn.execute("select pg_advisory_lock(543210)")
    try:
        with pytest.raises(AppError):
            await access().set_access(conn, uid, "grant")
    finally:
        await conn.execute("select pg_advisory_unlock(543210)")
    with pytest.raises(AppError):
        await access().set_access(conn, uuid4(), "grant")


async def test_s54_t08_canceled_work_releases_grant_lock(conn, users):
    uid, _ = users
    await access().set_access(conn, uid, "grant")
    entered = asyncio.Event()

    async def work():
        async with user_work(conn, uid):
            entered.set()
            await asyncio.Event().wait()

    task = asyncio.create_task(work())
    await asyncio.wait_for(entered.wait(), 2)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    other = await open_conn()
    try:
        assert await access().set_access(other, uid, "revoke") == "enforced"
    finally:
        await other.close()


async def test_s54_t06_denied_intent_before_claim_and_dispatch_continues(conn, users, monkeypatch):
    from app.sync import intents
    from tests.integration.test_s10_sync_db import course, material
    from tests.integration.test_s44_intents import sync

    denied, allowed = users
    monkeypatch.setenv("WORKSPACE_ACCESS_POLICY", "open")
    get_settings.cache_clear()
    for uid in users:
        await conn.execute("insert into connections(user_id,platform) values(%s,'canvas')", (uid,))
        await sync(conn, uid, [course(), material(text="synthetic")])
    old = await (
        await conn.execute("select * from processing_intents where user_id=%s", (denied,))
    ).fetchone()
    monkeypatch.setenv("WORKSPACE_ACCESS_POLICY", "invited")
    get_settings.cache_clear()
    await access().set_access(conn, allowed, "grant")
    with pytest.raises(AppError) as error:
        await intents.execute(
            conn, user_id=str(denied), intent_id=str(old["id"]), revision=str(old["revision"])
        )
    assert error.value.status == 403
    assert (
        await (
            await conn.execute("select * from processing_intents where user_id=%s", (denied,))
        ).fetchone()
        == old
    )
    queued = []

    async def defer(args):
        queued.append(args)

    assert await intents.dispatch_pending(conn, defer=defer) == 1
    assert len(queued) == 1 and queued[0]["user_id"] == str(allowed)


async def test_s54_t06_direct_source_delivery_denied_before_credential_read(
    conn, users, monkeypatch
):
    from app.core.crypto import encrypt, get_fernet
    from app.db.repositories import sync
    from app.sync import jobs
    from tests.integration.test_s46_source_fences import queued

    uid, _ = users
    monkeypatch.setenv("WORKSPACE_ACCESS_POLICY", "open")
    get_settings.cache_clear()
    await sync.upsert_connection_secret(
        conn, uid, "canvas", encrypt("synthetic", get_fernet()), "canvas_token"
    )
    job = await queued(conn, uid)
    before = await sync.get_run(conn, uid, job.sync_run_id)
    monkeypatch.setenv("WORKSPACE_ACCESS_POLICY", "invited")
    get_settings.cache_clear()

    async def forbidden(*args):
        pytest.fail("denied delivery read connector credentials")

    monkeypatch.setattr(jobs, "stored_credentials", forbidden)
    with pytest.raises(AppError) as error:
        await jobs.execute_sync(conn, job, final_attempt=True)
    assert error.value.status == 403
    assert await sync.get_run(conn, uid, job.sync_run_id) == before


async def test_s54_t08_lookup_failure_is_safe503_and_not_feed404(conn, users, monkeypatch):
    uid, _ = users
    token = await calendar.feed_token(conn, uid)
    original = psycopg.AsyncConnection.execute

    async def failed(self, query, *args, **kwargs):
        if "from workspace_access" in str(query).lower():
            raise psycopg.OperationalError("PRIVATE_LOOKUP_FAILURE")
        return await original(self, query, *args, **kwargs)

    monkeypatch.setattr(psycopg.AsyncConnection, "execute", failed)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app()), base_url="http://test"
    ) as client:
        for path in ["/me", f"/calendar/{token}.ics"]:
            response = await client.get(path, headers=auth_header(uid))
            assert response.status_code == 503 and "PRIVATE" not in response.text


async def test_s54_t07_sse_lifetime_drains_before_revocation(conn, users):
    from app.api import schemas

    uid, _ = users
    await access().set_access(conn, uid, "grant")
    entered, release = asyncio.Event(), asyncio.Event()

    class Runtime:
        calls = 0

        async def run(self, user, request):
            self.calls += 1
            yield schemas.TextEvent(delta="synthetic")
            entered.set()
            await release.wait()

    app = create_app()
    runtime = Runtime()
    app.state.chat_runtime = runtime
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        request = asyncio.create_task(
            client.post("/chat", headers=auth_header(uid), json={"message": "synthetic"})
        )
        try:
            await asyncio.wait_for(entered.wait(), 2)
            with pytest.raises(AppError) as busy:
                await access().set_access(conn, uid, "revoke")
            assert busy.value.status == 409
            release.set()
            assert (await request).status_code == 200
            await access().set_access(conn, uid, "revoke")
            assert (
                await client.post("/chat", headers=auth_header(uid), json={"message": "blocked"})
            ).status_code == 403
            assert runtime.calls == 1
        finally:
            release.set()
            if not request.done():
                request.cancel()


async def test_s54_t02_denied_posts_never_reach_side_effects(conn, users, monkeypatch):
    from app.connectors.canvas import service
    from app.sync import jobs

    uid, _ = users

    async def forbidden(*args, **kwargs):
        pytest.fail("denied request reached side effects")

    monkeypatch.setattr(service, "connect_canvas", forbidden)
    monkeypatch.setattr(jobs, "enqueue_sync", forbidden)

    class Runtime:
        def run(self, *args):
            pytest.fail("denied request reached provider")

    app = create_app()
    app.state.chat_runtime = Runtime()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        for route, payload in [
            ("/chat", {"message": "synthetic"}),
            ("/connections/canvas", {"token": "synthetic-not-a-real-token"}),
            ("/sync", {"platform": "canvas"}),
        ]:
            response = await client.post(route, headers=auth_header(uid), json=payload)
            assert response.status_code == 403, response.text
    assert await profiles.get_profile(conn, uid) is None


async def test_s54_t07_nested_guards_hold_until_outer_exit(conn, users):
    uid, _ = users
    await access().set_access(conn, uid, "grant")
    other = await open_conn()
    try:
        async with user_work(conn, uid):
            async with user_work(conn, uid):
                with pytest.raises(AppError) as error:
                    await access().set_access(other, uid, "revoke")
                assert error.value.status == 409
            with pytest.raises(AppError) as error:
                await access().set_access(other, uid, "revoke")
            assert error.value.status == 409
        assert await access().set_access(other, uid, "revoke") == "enforced"
    finally:
        await other.close()
