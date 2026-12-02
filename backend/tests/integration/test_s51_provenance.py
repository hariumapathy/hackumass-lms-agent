"""S51 synthetic vector provenance; never calls live providers or platforms."""

from contextlib import asynccontextmanager
from dataclasses import replace
from importlib import import_module
from uuid import uuid4

import pytest

from app.agent.tools.db_source import DbToolData
from app.connectors.base import DownloadRef
from app.core.embeddings import EmbeddingsConfigError, FakeEmbeddings
from app.db.models import Chunk
from app.db.repositories import agent as repo
from app.db.seed import seed_user
from app.sync.processing import MaterialSource, process_material, process_post
from app.sync.processing.failures import ProcessingFailure
from tests.integration.db import ONE_VEC, conn_fixture, create_auth_user, delete_auth_user
from tests.integration.test_s12_processing_db import FakeStorage, add_material, setup_course

pytestmark = pytest.mark.integration
FP = FakeEmbeddings().identity.fingerprint


@pytest.fixture
async def conn():
    async for c in conn_fixture():
        yield c


@pytest.fixture
async def user(conn):
    uid = await create_auth_user(conn)
    yield uid
    await delete_auth_user(conn, uid)


async def parent(conn, uid, kind):
    cid = await setup_course(conn, uid)
    if kind == "material":
        return await add_material(conn, uid, cid, mime="text/plain")
    return (
        await (
            await conn.execute(
                "insert into posts(user_id,course_id,platform,platform_id,source_url,content_hash,"
                "kind,title,body,posted_at) values (%s,%s,'piazza',%s,'https://example.edu/p','h',"
                "'piazza','Topic','Synthetic lesson',now()) returning id",
                (uid, cid, str(uuid4())),
            )
        ).fetchone()
    )["id"]


async def run(conn, uid, pid, kind, provider):
    if kind == "post":
        return await process_post(conn, uid, pid, embeddings=provider)
    return await process_material(
        conn,
        uid,
        pid,
        source=MaterialSource(text="Synthetic lesson"),
        embeddings=provider,
        storage=FakeStorage(),
    )


async def rows(conn, uid):
    return await (
        await conn.execute("select * from chunks where user_id=%s order by id", (uid,))
    ).fetchall()


async def test_s51_t01_raw_rows_remain_unknown_and_private(conn, user):
    pid = await parent(conn, user, "material")
    await conn.execute(
        "insert into chunks(user_id,course_id,material_id,text,token_count,embedding) "
        "select user_id,course_id,id,'legacyneedle',1,%s from materials where id=%s",
        (ONE_VEC, pid),
    )
    [row] = await rows(conn, user)
    assert row["embedding_fingerprint"] is None
    assert "embedding_fingerprint" in Chunk.model_fields
    assert "embedding_fingerprint" not in Chunk.model_validate(row).model_dump()


@pytest.mark.parametrize("query_fp", [None, FP])
async def test_s51_t02_matching_space_filters_before_candidates(conn, user, query_fp):
    pid = await parent(conn, user, "material")
    for fp, count in [(None, 31), ("different-space", 31), (FP, 1)]:
        for _ in range(count):
            await conn.execute(
                "insert into chunks(user_id,course_id,material_id,text,token_count,"
                "embedding,embedding_fingerprint) "
                "select user_id,course_id,id,%s,1,%s,%s from materials where id=%s",
                (
                    "lexicalneedle wrongonlyneedle" if fp == "different-space" else "lexicalneedle",
                    ONE_VEC,
                    fp,
                    pid,
                ),
            )
    found = await repo.search_chunks(
        conn, user, "unmatched", ONE_VEC, None, "any", None, 8, query_fingerprint=query_fp
    )
    assert len(found) == (1 if query_fp else 0)
    lexical = await repo.search_chunks(
        conn, user, "lexicalneedle", None, None, "any", None, 8, query_fingerprint=FP
    )
    assert len(lexical) == 8
    assert "embedding_fingerprint" not in lexical[0]
    wrong_lexical = await repo.search_chunks(
        conn, user, "wrongonlyneedle", ONE_VEC, None, "any", None, 8, query_fingerprint=FP
    )
    assert any("wrongonlyneedle" in r["text"] for r in wrong_lexical)


@pytest.mark.parametrize("kind", ["material", "post"])
async def test_s51_t04_new_processing_stamps_actual_identity(conn, user, kind):
    pid = await parent(conn, user, kind)
    assert await run(conn, user, pid, kind, FakeEmbeddings()) == "done"
    assert {r["embedding_fingerprint"] for r in await rows(conn, user)} == {FP}


@pytest.mark.parametrize("kind", ["material", "post"])
@pytest.mark.parametrize("fingerprint", [None, "different-space", FP])
async def test_s51_t05_unchanged_reuse_requires_verified_identity(conn, user, kind, fingerprint):
    pid = await parent(conn, user, kind)
    await run(conn, user, pid, kind, FakeEmbeddings())
    await conn.execute(
        "update chunks set embedding_fingerprint=%s where user_id=%s", (fingerprint, user)
    )
    before = await rows(conn, user)

    class NoEmbedding(FakeEmbeddings):
        async def embed(self, texts):
            pytest.fail("unchanged content must not be re-embedded")

    if fingerprint == FP:
        assert await run(conn, user, pid, kind, NoEmbedding()) == "unchanged"
    else:
        with pytest.raises(ProcessingFailure) as error:
            await run(conn, user, pid, kind, NoEmbedding())
        assert error.value.kind == "configuration"
    assert await rows(conn, user) == before


class Mutating(FakeEmbeddings):
    changed = False

    @property
    def identity(self):
        identity = super().identity
        return replace(identity, model="changed") if self.changed else identity

    async def embed(self, texts):
        result = await super().embed(texts)
        self.changed = True
        return result


@pytest.mark.parametrize("kind", ["material", "post"])
async def test_s51_t06_mutation_cannot_publish(conn, user, kind):
    pid = await parent(conn, user, kind)
    with pytest.raises(ProcessingFailure) as error:
        await run(conn, user, pid, kind, Mutating())
    assert error.value.kind == "configuration" and not await rows(conn, user)


async def test_s51_t06_query_identity_mutation_falls_back(conn, user):
    @asynccontextmanager
    async def same():
        yield conn

    assert await DbToolData(user, same, embedder=Mutating())._embed("synthetic query") is None


async def test_s51_t04_seed_stamps_only_generated_vectors(conn, user):
    await seed_user(conn, user, FakeEmbeddings(), namespace=f"s51-{uuid4()}")
    assert {r["embedding_fingerprint"] for r in await rows(conn, user)} == {FP}


async def test_s51_t06_seed_mutation_rolls_back(conn, user):
    with pytest.raises(EmbeddingsConfigError):
        await seed_user(conn, user, Mutating(), namespace=f"s51-{uuid4()}")
    assert not await rows(conn, user)


@pytest.mark.parametrize("kind", ["material", "post"])
async def test_s51_t05_mixed_current_chunks_do_not_reembed(conn, user, kind):
    pid = await parent(conn, user, kind)
    text = "A synthetic lesson about data structures and algorithms. " * 1200
    if kind == "post":
        await conn.execute("update posts set body=%s where id=%s", (text, pid))

    async def process(provider):
        if kind == "post":
            return await process_post(conn, user, pid, embeddings=provider)
        return await process_material(
            conn, user, pid, source=MaterialSource(text=text), embeddings=provider
        )

    await process(FakeEmbeddings())
    old = await rows(conn, user)
    assert len(old) > 1
    await conn.execute("update chunks set embedding_fingerprint=null where id=%s", (old[0]["id"],))
    old = await rows(conn, user)

    class Never(FakeEmbeddings):
        async def embed(self, texts):
            pytest.fail("mixed provenance must not spend on re-embedding")

    with pytest.raises(ProcessingFailure) as error:
        await process(Never())
    assert error.value.kind == "configuration" and await rows(conn, user) == old


async def test_s51_t06_identity_change_during_upload_preserves_evidence(conn, user):
    pid = await parent(conn, user, "material")
    provider = Mutating()
    # Only the upload changes identity in this test.
    provider.embed = FakeEmbeddings().embed

    class ChangedStorage(FakeStorage):
        async def upload(self, path, data, content_type):
            await super().upload(path, data, content_type)
            provider.changed = True

    async def download(ref):
        return b"Synthetic downloaded lesson"

    with pytest.raises(ProcessingFailure) as error:
        await process_material(
            conn,
            user,
            pid,
            source=MaterialSource(download=DownloadRef(url="https://example.edu/f")),
            embeddings=provider,
            downloader=download,
            storage=ChangedStorage(),
        )
    assert error.value.kind == "configuration" and not await rows(conn, user)
    row = await (
        await conn.execute("select storage_path from materials where id=%s", (pid,))
    ).fetchone()
    assert row["storage_path"] is None


@pytest.mark.parametrize("kind", ["material", "post"])
async def test_s51_t06_identity_change_during_unchanged_read_cannot_complete(
    conn, user, kind, monkeypatch
):
    pid = await parent(conn, user, kind)
    await run(conn, user, pid, kind, FakeEmbeddings())
    old = await rows(conn, user)
    provider = Mutating()
    module = import_module("app.sync.processing.process")
    original = module._current_texts

    async def changed(*args):
        result = await original(*args)
        provider.changed = True
        return result

    monkeypatch.setattr(module, "_current_texts", changed)
    with pytest.raises(ProcessingFailure) as error:
        await run(conn, user, pid, kind, provider)
    assert error.value.kind == "configuration" and await rows(conn, user) == old
