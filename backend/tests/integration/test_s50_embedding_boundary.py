"""S50 invalid processor output cannot upload or alter published evidence."""

import pytest

from app.connectors.base import DownloadRef
from app.core.embeddings import FakeEmbeddings
from app.sync.processing import MaterialSource, process_material
from app.sync.processing.failures import ProcessingFailure
from tests.integration.db import conn_fixture, create_auth_user, delete_auth_user
from tests.integration.test_s12_processing_db import (
    FakeStorage,
    add_material,
    chunks,
    material_row,
    setup_course,
)

pytestmark = pytest.mark.integration


@pytest.fixture
async def conn():
    async for c in conn_fixture():
        yield c


@pytest.mark.parametrize("extra", [False, True])
async def test_s50_t04_bad_batch_does_not_upload_or_switch_existing_evidence(conn, extra):
    uid = await create_auth_user(conn)
    try:
        cid = await setup_course(conn, uid)
        mid = await add_material(conn, uid, cid, mime="text/plain")
        storage = FakeStorage()

        class Bad(FakeEmbeddings):
            async def embed(self, texts):
                good = await super().embed(texts)
                return good + good if extra else [[0.0] * 1536]

        async def run(text, provider):
            async def download(ref):
                return text.encode()

            return await process_material(
                conn,
                uid,
                mid,
                source=MaterialSource(download=DownloadRef(url="https://example.edu/f")),
                downloader=download,
                storage=storage,
                embeddings=provider,
            )

        assert await run("original evidence", FakeEmbeddings()) == "done"
        old_files, old_chunks = dict(storage.files), await chunks(conn, mid)
        before = await material_row(conn, mid)
        await conn.execute("update materials set content_hash='new' where id=%s", (mid,))
        with pytest.raises(ProcessingFailure) as error:
            await run("replacement evidence", Bad())
        assert error.value.kind == "configuration"
        assert storage.files == old_files and await chunks(conn, mid) == old_chunks
        current = await material_row(conn, mid)
        assert (
            current["storage_path"] == before["storage_path"]
            and current["version"] == before["version"]
        )
    finally:
        await delete_auth_user(conn, uid)
