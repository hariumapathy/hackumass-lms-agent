"""S49 real worker path with synthetic accounts, fake embeddings/Storage and mocked HTTP."""

import httpx
import pytest
import respx

from app.connectors.base import DownloadRef
from app.core.crypto import encrypt, get_fernet
from app.core.embeddings import FakeEmbeddings
from app.core.settings import get_settings
from app.db.repositories import sync as connections
from app.sync import intents
from app.sync.processing import worker
from tests.integration.db import conn_fixture, create_auth_user, delete_auth_user
from tests.integration.test_s10_sync_db import NOW, course, material
from tests.integration.test_s12_processing_db import FakeStorage, chunks, material_row
from tests.integration.test_s44_intents import sync
from tests.integration.test_s48_publication import intent_args

pytestmark = pytest.mark.integration
FILE = "https://canvas.example/file"


@pytest.fixture
async def conn():
    async for c in conn_fixture():
        yield c


@pytest.fixture
async def user(conn, monkeypatch):
    uid = await create_auth_user(conn)
    monkeypatch.setenv("CANVAS_BASE_URL", "https://canvas.example")
    get_settings.cache_clear()
    await connections.upsert_connection_secret(
        conn, uid, "canvas", encrypt("original-test-token", get_fernet()), "canvas_token"
    )
    monkeypatch.setattr(worker, "get_embeddings", lambda **kwargs: FakeEmbeddings())
    monkeypatch.setattr(worker, "get_storage", lambda: FakeStorage())
    try:
        yield uid
    finally:
        await delete_auth_user(conn, uid)


async def observed(conn, user, *, inline=False):
    rec = (
        material(mime_type="text/plain", text="cached lesson")
        if inline
        else material(mime_type="text/plain", download=DownloadRef(url=FILE, filename="lesson.txt"))
    )
    await sync(conn, user, [course(), rec])
    return await (
        await conn.execute("select * from processing_intents where user_id=%s", (user,))
    ).fetchone()


async def test_s49_t01_capture_records_current_grant(conn, user):
    row = await observed(conn, user)
    grant = await (
        await conn.execute(
            "select c.id,s.revision from connections c join connection_secrets s "
            "on s.connection_id=c.id where c.user_id=%s",
            (user,),
        )
    ).fetchone()
    assert row.get("download_connection_id") == grant["id"]
    assert row.get("download_secret_revision") == grant["revision"]


@pytest.mark.parametrize("change", ["disconnect", "replace", "aba", "unbound"])
async def test_s49_t02_old_grant_causes_zero_requests(conn, user, change):
    row = await observed(conn, user)
    if change in {"disconnect", "aba"}:
        await connections.disconnect(conn, user, "canvas", NOW)
    if change in {"replace", "aba"}:
        await connections.upsert_connection_secret(
            conn, user, "canvas", encrypt("replacement-test-token", get_fernet()), "canvas_token"
        )
    if change == "unbound":
        await conn.execute(
            "update processing_intents set download_connection_id=null,"
            "download_secret_revision=null "
            "where id=%s",
            (row["id"],),
        )
    with respx.mock(assert_all_called=False) as router:
        router.get(FILE).respond(text="should not be downloaded")
        assert await intents.execute(conn, **intent_args(row)) == "blocked"
        assert not router.calls
    assert not await chunks(conn, row["material_id"])


async def test_s49_t02_cached_inline_works_after_disconnect(conn, user):
    row = await observed(conn, user, inline=True)
    await connections.disconnect(conn, user, "canvas", NOW)
    with respx.mock(assert_all_called=False) as router:
        assert await intents.execute(conn, **intent_args(row)) == "done"
        assert not router.calls


async def test_s49_t01_fresh_observation_rebinds_pending_download(conn, user):
    old = await observed(conn, user)
    await connections.upsert_connection_secret(
        conn, user, "canvas", encrypt("replacement-test-token", get_fernet()), "canvas_token"
    )
    new = await observed(conn, user)
    assert new["revision"] != old["revision"]
    with respx.mock(assert_all_called=False) as router:
        route = router.get(FILE).respond(text="fresh lesson")
        assert await intents.execute(conn, **intent_args(new)) == "done"
        assert route.calls[0].request.headers["authorization"] == "Bearer replacement-test-token"


async def test_s49_t04_disconnect_during_redirect_prevents_next_request(conn, user):
    row = await observed(conn, user)

    async def disconnect(request):
        await connections.disconnect(conn, user, "canvas", NOW)
        return httpx.Response(302, headers={"Location": "https://cdn.example/file"})

    with respx.mock(assert_all_called=False) as router:
        router.get(FILE).mock(side_effect=disconnect)
        target = router.get("https://cdn.example/file").respond(text="must not read")
        assert await intents.execute(conn, **intent_args(row)) == "blocked"
        assert not target.called
    assert (await material_row(conn, row["material_id"]))["storage_path"] is None


async def test_s49_t04_disconnect_after_response_cannot_publish(conn, user):
    row = await observed(conn, user)

    async def disconnect(request):
        await connections.disconnect(conn, user, "canvas", NOW)
        return httpx.Response(200, text="late old lesson")

    with respx.mock as router:
        router.get(FILE).mock(side_effect=disconnect)
        assert await intents.execute(conn, **intent_args(row)) == "blocked"
    assert not await chunks(conn, row["material_id"])
    assert (await material_row(conn, row["material_id"]))["storage_path"] is None


async def test_s49_t04_replacement_during_embeddings_cannot_publish_or_poison_account(
    conn, user, monkeypatch
):
    row = await observed(conn, user)

    class Replaced(FakeEmbeddings):
        async def embed(self, texts):
            await connections.upsert_connection_secret(
                conn,
                user,
                "canvas",
                encrypt("replacement-test-token", get_fernet()),
                "canvas_token",
            )
            return await super().embed(texts)

    monkeypatch.setattr(worker, "get_embeddings", lambda **kwargs: Replaced())
    with respx.mock as router:
        router.get(FILE).respond(text="downloaded lesson")
        assert await intents.execute(conn, **intent_args(row)) == "blocked"
    account = await connections.get_connection(conn, user, "canvas")
    assert account and account.status == "active" and account.last_error is None
    assert not await chunks(conn, row["material_id"])


async def test_s49_t05_replacement_between_guard_and_credential_read_is_rejected(
    conn, user, monkeypatch
):
    row = await observed(conn, user)
    original = worker.stored_credentials

    async def replace(c, uid, platform):
        await connections.upsert_connection_secret(
            conn, user, "canvas", encrypt("replacement-test-token", get_fernet()), "canvas_token"
        )
        return await original(c, uid, platform)

    monkeypatch.setattr(worker, "stored_credentials", replace)
    with respx.mock(assert_all_called=False) as router:
        router.get(FILE).respond(text="must not be read")
        assert await intents.execute(conn, **intent_args(row)) == "blocked"
        assert not router.calls


async def test_s49_t05_direct_unbound_worker_never_downloads(conn, user):
    from app.sync.processing.failures import ProcessingFailure

    row = await observed(conn, user)
    with respx.mock(assert_all_called=False) as router:
        router.get(FILE).respond(text="must not be read")
        with pytest.raises(ProcessingFailure) as error:
            await worker.run_process_material(
                conn,
                user,
                row["material_id"],
                {"download": {"url": FILE, "filename": "lesson.txt"}},
            )
        assert error.value.kind == "source_auth" and not router.calls


@pytest.mark.parametrize("reason", ["configuration", "permanent", "exhausted"])
async def test_s49_t05_stopped_work_requires_resume_then_fresh_observation(conn, user, reason):
    from app.db.repositories import processing

    old = await observed(conn, user)
    await conn.execute(
        "update processing_intents set blocked_reason=%s,attempts=4 where id=%s",
        (reason, old["id"]),
    )
    await connections.upsert_connection_secret(
        conn, user, "canvas", encrypt("replacement-test-token", get_fernet()), "canvas_token"
    )
    stopped = await observed(conn, user)
    assert stopped["revision"] == old["revision"] and stopped["blocked_reason"] == reason
    assert stopped["download_secret_revision"] == old["download_secret_revision"]
    assert stopped["attempts"] == 4
    if reason != "permanent":
        assert await processing.resume(conn, user) == 1
        fresh = await observed(conn, user)
        assert fresh["download_secret_revision"] != old["download_secret_revision"]
        assert fresh["blocked_reason"] is None
