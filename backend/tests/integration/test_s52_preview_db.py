"""S52 synthetic owner-scoped metadata snapshots; no paid/provider calls."""

import json
from importlib import import_module
from uuid import uuid4

import pytest

from app.core.embeddings import FakeEmbeddings
from tests.integration.db import (
    ONE_VEC,
    conn_fixture,
    create_auth_user,
    delete_auth_user,
    open_conn,
)
from tests.integration.test_s12_processing_db import add_material, setup_course

pytestmark = pytest.mark.integration
FP = FakeEmbeddings().identity.fingerprint
SENTINEL = "PRIVATE_NEVER_OUTPUT_π"


@pytest.fixture
async def conn():
    async for c in conn_fixture():
        yield c


@pytest.fixture
async def account(conn):
    uid = await create_auth_user(conn)
    cid = await setup_course(conn, uid)
    mid = await add_material(conn, uid, cid, mime="text/plain")
    yield uid, cid, mid
    await delete_auth_user(conn, uid)


async def chunk(conn, uid, cid, mid, fp=None, current=True, text=SENTINEL):
    row = await (
        await conn.execute(
            "insert into chunks(user_id,course_id,material_id,text,token_count,embedding,"
            "embedding_fingerprint,is_current) values(%s,%s,%s,%s,1,%s,%s,%s) returning id",
            (uid, cid, mid, text, ONE_VEC, fp, current),
        )
    ).fetchone()
    return row["id"]


def module():
    return import_module("app.db.embedding_preview")


async def preview(conn, uid, **kwargs):
    return await module().build_preview(conn, uid, FakeEmbeddings().identity, **kwargs)


async def test_s52_t02_candidates_owned_current_live(conn, account):
    uid, cid, mid = account
    expected = [await chunk(conn, uid, cid, mid), await chunk(conn, uid, cid, mid, fp="wrong")]
    await chunk(conn, uid, cid, mid, fp=FP)
    await chunk(conn, uid, cid, mid, current=False)
    removed = await add_material(conn, uid, cid, mime="text/plain", pid="removed-preview")
    await conn.execute("update materials set status='removed' where id=%s", (removed,))
    await chunk(conn, uid, cid, removed)
    other = await bare_course(conn, uid)
    await chunk(conn, uid, other, mid)
    foreign = await create_auth_user(conn)
    try:
        fc = await setup_course(conn, foreign)
        fm = await add_material(conn, foreign, fc, mime="text/plain")
        await chunk(conn, foreign, fc, fm)
        await chunk(conn, uid, cid, fm)
        result = await preview(conn, uid)
        assert [r["chunk_id"] for r in result["candidates"]] == expected
        assert result["advisory_only"] and not result["execution_supported"]
    finally:
        await delete_auth_user(conn, foreign)


async def test_s52_t03_scope_owner_course(conn, account):
    uid, cid, mid = account
    await chunk(conn, uid, cid, mid)
    empty = await bare_course(conn, uid)
    assert not (await preview(conn, uid, course_id=empty))["candidates"]
    for owner, course in [(uuid4(), None), (uid, uuid4())]:
        with pytest.raises(module().PreviewError):
            await preview(conn, owner, course_id=course)
    assert len((await preview(conn, uid, course_id=cid))["candidates"]) == 1


async def test_s52_t03_pending_deletion(conn, account):
    uid, _, _ = account
    await conn.execute("insert into account_data_state(user_id,state) values(%s,'pending')", (uid,))
    with pytest.raises(module().PreviewError):
        await preview(conn, uid)


@pytest.mark.parametrize("byte_bound", [False, True])
async def test_s52_t04_exact_overflow(conn, account, byte_bound):
    uid, cid, mid = account
    await chunk(conn, uid, cid, mid)
    limits = module().PreviewLimits(max_chunks=1, max_bytes=len(SENTINEL.encode()))
    assert len((await preview(conn, uid, limits=limits))["candidates"]) == 1
    if byte_bound:
        await conn.execute("update chunks set text=text || %s where user_id=%s", ("x", uid))
    else:
        await chunk(conn, uid, cid, mid)
    with pytest.raises(module().PreviewError):
        await preview(conn, uid, limits=limits)


async def test_s52_t05_safe_metadata_readonly_unchanged(conn, account, monkeypatch):
    uid, cid, mid = account
    await chunk(conn, uid, cid, mid)
    before = await (await conn.execute("select * from chunks where user_id=%s", (uid,))).fetchall()
    mod = module()
    original = mod._candidates

    async def inspect(connection, *args, **kwargs):
        assert (await (await connection.execute("show transaction_read_only")).fetchone())[
            "transaction_read_only"
        ] == "on"
        assert (await (await connection.execute("show transaction_isolation")).fetchone())[
            "transaction_isolation"
        ] == "repeatable read"
        from psycopg.errors import ReadOnlySqlTransaction

        with pytest.raises(ReadOnlySqlTransaction):
            async with connection.transaction():
                await connection.execute(
                    "update chunks set is_current=false where user_id=%s", (uid,)
                )
        return await original(connection, *args, **kwargs)

    monkeypatch.setattr(mod, "_candidates", inspect)
    result = await preview(conn, uid)
    rendered = json.dumps(result)
    assert (
        SENTINEL not in rendered and "https://" not in rendered and '"embedding":' not in rendered
    )
    assert result["candidates"][0]["text_bytes"] == len(SENTINEL.encode())
    assert len(result["candidates"][0]["text_sha256"]) == 64
    assert (
        await (await conn.execute("select * from chunks where user_id=%s", (uid,))).fetchall()
        == before
    )


async def test_s52_t06_digest_stable_sensitive(conn, account):
    uid, cid, mid = account
    await chunk(conn, uid, cid, mid)
    a = await preview(conn, uid)
    b = await preview(conn, uid)
    assert a["snapshot_at"] != b["snapshot_at"] and a["plan_digest"] == b["plan_digest"]
    await conn.execute("update chunks set text=text || %s where user_id=%s", (" changed", uid))
    assert (await preview(conn, uid))["plan_digest"] != a["plan_digest"]
    c = await preview(conn, uid)
    await conn.execute("update materials set content_hash='new-source' where id=%s", (mid,))
    assert (await preview(conn, uid))["plan_digest"] != c["plan_digest"]


async def test_s52_t07_deletion_recheck_and_unlock(conn, account, monkeypatch):
    uid, cid, mid = account
    await chunk(conn, uid, cid, mid)
    mod = module()
    original = mod._candidates
    other = await open_conn()

    async def race(connection, *args, **kwargs):
        await other.execute(
            "insert into account_data_state(user_id,state) values(%s,'pending')", (uid,)
        )
        return await original(connection, *args, **kwargs)

    monkeypatch.setattr(mod, "_candidates", race)
    try:
        with pytest.raises(mod.PreviewError):
            await preview(conn, uid)
        row = await (
            await other.execute(
                "select pg_try_advisory_lock(hashtextextended(%s,0)) as locked",
                (f"account-data:{uid}",),
            )
        ).fetchone()
        assert row is not None and row["locked"]
        await other.execute(
            "select pg_advisory_unlock(hashtextextended(%s,0))", (f"account-data:{uid}",)
        )
    finally:
        await other.close()


async def test_s52_t07_active_transaction_rejected(conn, account):
    uid, _, _ = account
    async with conn.transaction():
        with pytest.raises(module().PreviewError):
            await preview(conn, uid)


async def bare_course(conn, uid):
    row = await (
        await conn.execute(
            "insert into courses(user_id,name) values(%s,'Synthetic extra course') returning id",
            (uid,),
        )
    ).fetchone()
    return row["id"]


async def test_s52_t02_posts_and_processing_stops_recorded_not_reset(conn, account):
    uid, cid, mid = account
    pid = (
        await (
            await conn.execute(
                "insert into posts(user_id,course_id,kind,title,body,platform,platform_id,"
                "source_url,content_hash,posted_at) values(%s,%s,'piazza','Private',"
                "'Private body','piazza',%s,"
                "'https://example.edu/private','post-hash',now()) returning id",
                (uid, cid, str(uuid4())),
            )
        ).fetchone()
    )["id"]
    await conn.execute(
        "insert into chunks(user_id,course_id,post_id,text,token_count,embedding) "
        "values(%s,%s,%s,%s,1,%s)",
        (uid, cid, pid, SENTINEL, ONE_VEC),
    )
    await conn.execute(
        "insert into processing_intents(user_id,post_id,source_hash,attempts,blocked_reason) "
        "values(%s,%s,'post-hash',4,'exhausted')",
        (uid, pid),
    )
    result = await preview(conn, uid)
    [candidate] = result["candidates"]
    assert candidate["parent_type"] == "post" and candidate["parent_id"] == str(pid)
    assert candidate["attempts"] == 4 and candidate["blocked_reason"] == "exhausted"
    assert "Private body" not in json.dumps(result)
    assert (
        await (
            await conn.execute(
                "select attempts,blocked_reason from processing_intents where user_id=%s",
                (uid,),
            )
        ).fetchone()
    ) == {"attempts": 4, "blocked_reason": "exhausted"}


async def test_s52_t07_source_change_is_coherent_snapshot(conn, account, monkeypatch):
    uid, cid, mid = account
    await chunk(conn, uid, cid, mid)
    mod = module()
    original = mod._candidates
    other = await open_conn()
    old_revision = (
        await (
            await conn.execute(
                "select source_revision from materials where id=%s",
                (mid,),
            )
        ).fetchone()
    )["source_revision"]

    async def race(connection, *args, **kwargs):
        await other.execute("update materials set content_hash='later-hash' where id=%s", (mid,))
        await other.execute("update chunks set text='later content' where user_id=%s", (uid,))
        return await original(connection, *args, **kwargs)

    monkeypatch.setattr(mod, "_candidates", race)
    try:
        [candidate] = (await preview(conn, uid))["candidates"]
        assert candidate["source_revision"] == str(old_revision)
        assert candidate["text_bytes"] == len(SENTINEL.encode())
        assert candidate["source_hash"] != "later-hash"
    finally:
        await other.close()


async def test_s52_t06_digest_captures_limits_target_scope(conn, account):
    from dataclasses import replace

    uid, cid, mid = account
    await chunk(conn, uid, cid, mid)
    original = (await preview(conn, uid))["plan_digest"]
    assert (await preview(conn, uid, course_id=cid))["plan_digest"] != original
    assert (await preview(conn, uid, limits=module().PreviewLimits(max_chunks=99)))[
        "plan_digest"
    ] != original
    target = replace(FakeEmbeddings().identity, model="other-public-model")
    assert (await module().build_preview(conn, uid, target))["plan_digest"] != original


async def test_s52_t08_actual_cli_synthetic_account(conn, account):
    import asyncio
    import sys

    uid, cid, mid = account
    await chunk(conn, uid, cid, mid)
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "app.cli",
        "embedding-backfill-preview",
        "--user-id",
        str(uid),
        "--course-id",
        str(cid),
        "--target-provider",
        "gemini",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=15)
    assert process.returncode == 0 and not stderr
    result = json.loads(stdout)
    assert result["candidate_count"] == 1 and result["target"]["provider"] == "gemini"
    assert result["target"]["adapter"] == "https://generativelanguage.googleapis.com/v1beta/openai"
    assert SENTINEL not in stdout.decode() and "example.edu" not in stdout.decode()
    assert not result["execution_supported"]
