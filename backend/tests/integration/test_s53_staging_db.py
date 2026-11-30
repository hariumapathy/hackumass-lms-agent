"""S53 synthetic approved staging. Never invokes a live embedding or Storage service."""

import asyncio
import json
from importlib import import_module
from uuid import uuid4

import pytest
from cryptography.fernet import Fernet

from app.core.embeddings import FakeEmbeddings
from app.db.embedding_preview import build_preview
from tests.integration.db import (
    ONE_VEC,
    conn_fixture,
    create_auth_user,
    delete_auth_user,
    open_conn,
)
from tests.integration.test_s12_processing_db import add_material, setup_course

pytestmark = pytest.mark.integration
TEXT = "SYNTHETIC_PRIVATE_LESSON_π"


class Store:
    def __init__(self):
        self.files = {}
        self.writes = 0
        self.deleted = []

    async def download(self, path):
        return self.files.get(path)

    async def upload(self, path, data, content_type):
        assert path not in self.files
        self.writes += 1
        self.files[path] = data

    async def delete_prefix(self, prefix):
        self.deleted.append(prefix)
        found = [p for p in self.files if p.startswith(prefix + "/")]
        for p in found:
            del self.files[p]
        return len(found)


class Provider(FakeEmbeddings):
    calls = 0

    async def embed(self, texts):
        self.calls += 1
        return await super().embed(texts)


@pytest.fixture
async def conn():
    async for c in conn_fixture():
        yield c


@pytest.fixture
async def case(conn):
    uid = await create_auth_user(conn)
    cid = await setup_course(conn, uid)
    mid = await add_material(conn, uid, cid, mime="text/plain")
    await conn.execute(
        "insert into chunks(user_id,course_id,material_id,text,token_count,embedding) "
        "values(%s,%s,%s,%s,1,%s)",
        (uid, cid, mid, TEXT, ONE_VEC),
    )
    preview = await build_preview(conn, uid, FakeEmbeddings().identity)
    yield {
        "uid": uid,
        "cid": cid,
        "mid": mid,
        "preview": preview,
        "store": Store(),
        "key": Fernet(Fernet.generate_key()),
        "provider": Provider(),
    }
    await delete_auth_user(conn, uid)


def mod():
    return import_module("app.db.embedding_staging")


async def stage(conn, case, **kwargs):
    params = {
        "expected_digest": case["preview"]["plan_digest"],
        "approved": True,
        "provider_factory": lambda: case["provider"],
        "storage": case["store"],
        "fernet": case["key"],
    }
    params.update(kwargs)
    return await mod().stage_embeddings(conn, case["uid"], FakeEmbeddings().identity, **params)


async def live(conn, uid):
    return await (
        await conn.execute("select * from chunks where user_id=%s order by id", (uid,))
    ).fetchall()


async def test_s53_t04_encrypts_without_live_changes_and_replay_is_lazy(conn, case):
    before = await live(conn, case["uid"])
    result = await stage(conn, case)
    assert result["staged"] and not result["reused"] and result["chunk_count"] == 1
    assert result["stage_path"].startswith(f"users/{case['uid']}/embedding-staging/v1/")
    encrypted = case["store"].files[result["stage_path"]]
    assert TEXT.encode() not in encrypted
    envelope = json.loads(case["key"].decrypt(encrypted))
    assert (
        TEXT not in json.dumps(envelope)
        and envelope["preview"]["plan_digest"] == result["preview_digest"]
    )
    assert await live(conn, case["uid"]) == before

    def forbidden():
        pytest.fail("replay constructed provider")

    replay = await stage(conn, case, provider_factory=forbidden)
    assert replay["reused"] and case["provider"].calls == 1 and case["store"].writes == 1


@pytest.mark.parametrize("change", ["text", "source", "unknown_owner", "approval"])
async def test_s53_t01_t02_rejects_before_spend(conn, case, change):
    if change == "text":
        await conn.execute("update chunks set text='new' where user_id=%s", (case["uid"],))
    elif change == "source":
        await conn.execute("update materials set content_hash='new' where id=%s", (case["mid"],))
    elif change == "unknown_owner":
        case["uid"] = uuid4()
    with pytest.raises(mod().StagingError):
        await stage(conn, case, approved=change != "approval")
    assert case["provider"].calls == 0 and case["store"].writes == 0


@pytest.mark.parametrize("corrupt", ["ciphertext", "key", "owner", "ids", "vector"])
async def test_s53_t06_cached_artifact_validation(conn, case, corrupt):
    result = await stage(conn, case)
    path = result["stage_path"]
    if corrupt == "ciphertext":
        case["store"].files[path] = b"corrupt"
    elif corrupt == "key":
        case["key"] = Fernet(Fernet.generate_key())
    else:
        envelope = json.loads(case["key"].decrypt(case["store"].files[path]))
        if corrupt == "owner":
            envelope["preview"]["user_id"] = str(uuid4())
        elif corrupt == "ids":
            envelope["vectors"][0]["chunk_id"] += 1
        else:
            envelope["vectors"][0]["vector"] = [0.0] * 1536
        case["store"].files[path] = case["key"].encrypt(json.dumps(envelope).encode())
    with pytest.raises(mod().StagingError):
        await stage(conn, case)
    assert case["provider"].calls == 1 and case["store"].writes == 1


@pytest.mark.parametrize("bad", ["count", "identity", "failure"])
async def test_s53_t05_provider_failures_never_stage(conn, case, bad):
    class Bad(Provider):
        async def embed(self, texts):
            out = await super().embed(texts)
            if bad == "identity":
                self.model = "changed"
            if bad == "failure":
                raise RuntimeError(TEXT)
            return out + out if bad == "count" else out

    case["provider"] = Bad()
    before = await live(conn, case["uid"])
    with pytest.raises(mod().StagingError):
        await stage(conn, case)
    assert not case["store"].files and await live(conn, case["uid"]) == before


@pytest.mark.parametrize("during", ["provider", "upload"])
async def test_s53_t08_source_changes_suppress_stage(conn, case, during):
    async def change():
        await conn.execute("update materials set content_hash='new' where id=%s", (case["mid"],))

    if during == "provider":

        class Changed(Provider):
            async def embed(self, texts):
                out = await super().embed(texts)
                await change()
                return out

        case["provider"] = Changed()
    else:
        original = case["store"].upload

        async def upload(*args):
            await original(*args)
            await change()

        case["store"].upload = upload
    with pytest.raises(mod().StagingError):
        await stage(conn, case)
    assert not case["store"].files


async def test_s53_t07_same_plan_busy_and_cancellation_releases(conn, case):
    entered, release = asyncio.Event(), asyncio.Event()

    class Paused(Provider):
        async def embed(self, texts):
            entered.set()
            await release.wait()
            return await super().embed(texts)

    case["provider"] = Paused()
    task = asyncio.create_task(stage(conn, case))
    other = await open_conn()
    try:
        await asyncio.wait_for(entered.wait(), 2)
        with pytest.raises(mod().StagingError):
            await stage(other, case)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        # No leaked plan lock; fresh call succeeds.
        release.set()
        assert (await stage(other, case))["staged"]
    finally:
        task.cancel()
        await other.close()


async def test_s53_t09_zero_candidates_no_factory_or_upload(conn, case):
    await conn.execute(
        "update chunks set embedding_fingerprint=%s where user_id=%s",
        (FakeEmbeddings().identity.fingerprint, case["uid"]),
    )
    case["preview"] = await build_preview(conn, case["uid"], FakeEmbeddings().identity)

    def forbidden():
        pytest.fail("empty plan constructed provider")

    result = await stage(conn, case, provider_factory=forbidden)
    assert result["chunk_count"] == 0 and case["store"].writes == 0


@pytest.mark.parametrize("change", ["source", "deletion"])
async def test_s53_t08_replay_revalidates_after_download(conn, case, change):
    result = await stage(conn, case)
    original = case["store"].download

    async def changed(path):
        data = await original(path)
        if change == "source":
            await conn.execute(
                "update materials set content_hash='new' where id=%s", (case["mid"],)
            )
        else:
            await conn.execute(
                "insert into account_data_state(user_id,state) values(%s,'pending')", (case["uid"],)
            )
        return data

    case["store"].download = changed
    with pytest.raises(mod().StagingError):
        await stage(conn, case)
    assert result["stage_path"] in case["store"].files
    assert case["provider"].calls == 1 and not case["store"].deleted


async def test_s53_t08_existing_clear_data_removes_only_owner_stage(conn, case):
    from app.db.deletion import clear_user_data

    result = await stage(conn, case)
    other_path = f"users/{uuid4()}/embedding-staging/v1/other/stage.fernet"
    case["store"].files[other_path] = b"another synthetic owner's file"
    await clear_user_data(conn, case["uid"], storage=case["store"])
    assert result["stage_path"] not in case["store"].files
    assert case["store"].files[other_path] == b"another synthetic owner's file"


async def test_s53_t07_cancellation_during_upload_waits_for_scoped_cleanup(conn, case):
    entered, cleanup_started, release_cleanup = asyncio.Event(), asyncio.Event(), asyncio.Event()
    upload = case["store"].upload
    delete = case["store"].delete_prefix

    async def paused_upload(*args):
        await upload(*args)
        entered.set()
        await asyncio.Event().wait()

    async def cleanup(prefix):
        cleanup_started.set()
        await release_cleanup.wait()
        return await delete(prefix)

    case["store"].upload, case["store"].delete_prefix = paused_upload, cleanup
    task = asyncio.create_task(stage(conn, case))
    other = await open_conn()
    try:
        await asyncio.wait_for(entered.wait(), 2)
        task.cancel()
        await asyncio.wait_for(cleanup_started.wait(), 2)
        # Exclusive clear-data barrier cannot pass while cleanup is in flight.
        lock_key = f"account-data:{case['uid']}"
        locked = await (
            await other.execute(
                "select pg_try_advisory_lock(hashtextextended(%s,0)) as locked", (lock_key,)
            )
        ).fetchone()
        assert locked is not None and not locked["locked"]
        assert not task.done()
        release_cleanup.set()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert not case["store"].files and len(case["store"].deleted) == 1
        locked = await (
            await other.execute(
                "select pg_try_advisory_lock(hashtextextended(%s,0)) as locked", (lock_key,)
            )
        ).fetchone()
        assert locked is not None and locked["locked"]
        await other.execute("select pg_advisory_unlock(hashtextextended(%s,0))", (lock_key,))
    finally:
        task.cancel()
        release_cleanup.set()
        await other.close()


async def test_s53_t09_runtime_cap_and_cleanup_failure_release_locks(conn, case, monkeypatch):
    monkeypatch.setattr(mod(), "WORK_TIMEOUT_SECONDS", 0.05)
    entered = asyncio.Event()

    class Slow(Provider):
        async def embed(self, texts):
            entered.set()
            await asyncio.Event().wait()

    case["provider"] = Slow()
    with pytest.raises(mod().StagingError):
        await stage(conn, case)
    assert entered.is_set() and not case["store"].files
    case["provider"] = Provider()
    monkeypatch.setattr(mod(), "WORK_TIMEOUT_SECONDS", 2)
    assert (await stage(conn, case))["staged"]


async def test_s53_t05_identity_change_during_prebatch_refresh_stops_before_call(
    conn, case, monkeypatch
):
    original = mod().build_preview
    calls = 0

    async def changed(*args, **kwargs):
        nonlocal calls
        result = await original(*args, **kwargs)
        calls += 1
        if calls == 4:
            case["provider"].model = "replacement"
        return result

    monkeypatch.setattr(mod(), "build_preview", changed)
    with pytest.raises(mod().StagingError):
        await stage(conn, case)
    assert case["provider"].calls == 0 and not case["store"].files


async def test_s53_t05_provider_cannot_mutate_previously_validated_batch(conn, case):
    from app.core.embeddings import validate_vectors
    from app.db.embedding_preview import PreviewLimits

    await conn.execute(
        "insert into chunks(user_id,course_id,material_id,text,token_count,embedding) "
        "select %s,%s,%s,%s,1,%s from generate_series(1,100)",
        (case["uid"], case["cid"], case["mid"], TEXT, ONE_VEC),
    )
    limits = PreviewLimits(max_chunks=200)
    case["preview"] = await build_preview(
        conn, case["uid"], FakeEmbeddings().identity, limits=limits
    )

    class ReusesBuffers(Provider):
        first = None

        async def embed(self, texts):
            result = await super().embed(texts)
            if self.first is None:
                self.first = result
            else:
                self.first[0][:] = [0.0] * 1536
            return result

    case["provider"] = ReusesBuffers()
    result = await stage(conn, case, limits=limits)
    envelope = json.loads(case["key"].decrypt(case["store"].files[result["stage_path"]]))
    validate_vectors([entry["vector"] for entry in envelope["vectors"]], 101)
    assert case["provider"].calls == 2


async def test_s53_t04_staging_preserves_existing_intent_stops(conn, case):
    await conn.execute(
        "insert into processing_intents(user_id,material_id,source_hash,blocked_reason,attempts) "
        "values(%s,%s,'h','exhausted',4)",
        (case["uid"], case["mid"]),
    )
    case["preview"] = await build_preview(conn, case["uid"], FakeEmbeddings().identity)
    before = await (
        await conn.execute("select * from processing_intents where user_id=%s", (case["uid"],))
    ).fetchall()
    assert (await stage(conn, case))["staged"]
    assert (
        await (
            await conn.execute("select * from processing_intents where user_id=%s", (case["uid"],))
        ).fetchall()
        == before
    )


async def test_s53_t09_storage_bad400_stops_before_provider(conn, case):
    import httpx

    from app.sync.processing.storage import SupabaseStorage

    def response(request):
        return httpx.Response(400, json={"message": "Bad credential"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(response)) as client:
        adapter = mod().BoundedStagingStorage(
            SupabaseStorage("https://storage.example", "synthetic", client=client)
        )
        with pytest.raises(mod().StagingError):
            await stage(conn, case, storage=adapter)
    assert case["provider"].calls == 0


@pytest.mark.parametrize("cached", [False, True])
async def test_s53_t09_artifact_caps_fail_closed(conn, case, monkeypatch, cached):
    if cached:
        await stage(conn, case)
    monkeypatch.setattr(mod(), "MAX_ARTIFACT_BYTES", 8)
    with pytest.raises(mod().StagingError):
        await stage(conn, case)
    assert case["provider"].calls == 1
    assert case["store"].writes == (1 if cached else 0)
    assert not case["store"].deleted


async def test_s53_t08_definite_upload_conflict_does_not_delete_existing_object(conn, case):
    from app.sync.processing.storage import StorageError

    async def conflict(path, data, content_type):
        case["store"].files[path] = b"older ambiguous upload now visible"
        raise StorageError("conflict", status_code=409)

    case["store"].upload = conflict
    with pytest.raises(mod().StagingError):
        await stage(conn, case)
    assert list(case["store"].files.values()) == [b"older ambiguous upload now visible"]
    assert not case["store"].deleted
