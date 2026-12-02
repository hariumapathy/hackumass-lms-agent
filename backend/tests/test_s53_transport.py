"""S53 staging must reject redirects even with an injected redirect-following client."""

import httpx
import pytest

from app.db.embedding_staging import BoundedStagingStorage
from app.sync.processing.storage import StorageError, SupabaseStorage


async def test_s53_t09_upload_disables_injected_client_redirects():
    calls = []

    async def respond(request):
        calls.append(request.url.host)
        if request.url.host == "storage.test":
            return httpx.Response(302, headers={"Location": "https://redirect.test/target"})
        return httpx.Response(200)

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(respond), follow_redirects=True
    ) as client:
        storage = BoundedStagingStorage(
            SupabaseStorage("https://storage.test", "synthetic-service-key", client=client)
        )
        with pytest.raises(StorageError):
            await storage.upload(
                "users/synthetic/stage.fernet", b"synthetic", "application/octet-stream"
            )
    assert calls == ["storage.test"]
