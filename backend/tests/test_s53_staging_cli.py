"""S53 CLI boundaries; no real provider, platform or retained-account work."""

from uuid import uuid4

import pytest

from app import cli


def args():
    return [
        "embedding-backfill-stage",
        "--user-id",
        str(uuid4()),
        "--target-provider",
        "fake",
        "--expected-preview-digest",
        "preview-v1:" + "a" * 64,
    ]


@pytest.mark.parametrize(
    "extra",
    [
        [],
        ["--approve-embedding-spend", "--max-chunks", "0"],
        ["--approve-embedding-spend", "--max-bytes", "10485761"],
    ],
)
def test_s53_t01_invalid_args_before_runtime(extra, capsys):
    with pytest.raises(SystemExit) as error:
        cli.main(args() + extra)
    assert error.value.code == 2 and capsys.readouterr().out == ""


def test_s53_t01_bad_digest_rejected_before_runtime(capsys):
    values = args()
    values[-1] = "../private"
    with pytest.raises(SystemExit) as error:
        cli.main(values + ["--approve-embedding-spend"])
    assert error.value.code == 2 and capsys.readouterr().out == ""


def test_s53_t10_runtime_error_sanitized(monkeypatch, capsys):
    import psycopg

    async def fail(*args, **kwargs):
        raise RuntimeError("PRIVATE_DSN_KEY_TEXT")

    monkeypatch.setattr(psycopg.AsyncConnection, "connect", fail)
    assert cli.main(args() + ["--approve-embedding-spend"]) == 1
    result = capsys.readouterr()
    assert result.out == "" and "PRIVATE_DSN_KEY_TEXT" not in result.err


@pytest.mark.parametrize("declared", [False, True])
async def test_s53_t09_storage_stream_enforces_cap_without_buffering(declared, monkeypatch):
    import httpx

    from app.db import embedding_staging as staging
    from app.sync.processing.storage import StorageError, SupabaseStorage

    monkeypatch.setattr(staging, "MAX_ARTIFACT_BYTES", 128)
    consumed = []

    class Body(httpx.AsyncByteStream):
        async def __aiter__(self):
            for index in range(4):
                consumed.append(index)
                yield b"x" * 80

    def reply(request):
        return httpx.Response(
            200, headers={"content-length": "320"} if declared else {}, stream=Body()
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
        adapter = staging.BoundedStagingStorage(
            SupabaseStorage("https://storage.example", "synthetic", client=client)
        )
        with pytest.raises(StorageError):
            await adapter.download("trusted/generated/path")
    assert consumed == ([] if declared else [0, 1])


@pytest.mark.parametrize(
    "message,missing",
    [("Object not found", True), ("Bucket not found", True), ("Bad credential", False)],
)
async def test_s53_t09_storage_400_requires_confirmed_missing(message, missing):
    import httpx

    from app.db import embedding_staging as staging
    from app.sync.processing.storage import StorageError, SupabaseStorage

    def reply(request):
        return httpx.Response(400, json={"message": message})

    async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
        adapter = staging.BoundedStagingStorage(
            SupabaseStorage("https://storage.example", "synthetic", client=client)
        )
        if missing:
            assert await adapter.download("trusted/generated/path") is None
        else:
            with pytest.raises(StorageError):
                await adapter.download("trusted/generated/path")


def test_s53_t01_production_fake_rejected_before_storage_or_database(monkeypatch, capsys):
    from app.core import crypto, settings
    from app.core.settings import Settings
    from app.db import embedding_staging

    configured = Settings().model_copy(update={"app_env": "production"})
    monkeypatch.setattr(settings, "get_settings", lambda: configured)
    monkeypatch.setattr(crypto, "get_fernet", lambda: object())
    touched = []

    def forbidden():
        touched.append(True)
        raise RuntimeError("must not construct storage")

    monkeypatch.setattr(embedding_staging, "get_staging_storage", forbidden)
    assert cli.main(args() + ["--approve-embedding-spend"]) == 1
    assert not touched and capsys.readouterr().out == ""


def test_s53_t10_cli_success_uses_lazy_provider_with_retries_disabled(monkeypatch, capsys):
    import json

    import psycopg

    from app.core import crypto, embeddings
    from app.db import embedding_staging

    calls = []

    class Connection:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

    async def connect(*args, **kwargs):
        assert kwargs["autocommit"] and kwargs["options"] == "-c statement_timeout=5000"
        return Connection()

    def factory(settings, *, max_retries):
        calls.append((settings.embeddings_provider, max_retries))
        return object()

    async def stage(*args, **kwargs):
        assert calls == []
        kwargs["provider_factory"]()
        return {
            "staged": True,
            "reused": False,
            "chunk_count": 1,
            "preview_digest": kwargs["expected_digest"],
            "stage_path": "synthetic/metadata/path",
        }

    monkeypatch.setattr(psycopg.AsyncConnection, "connect", connect)
    monkeypatch.setattr(crypto, "get_fernet", lambda: object())
    monkeypatch.setattr(embeddings, "get_embeddings", factory)
    monkeypatch.setattr(embedding_staging, "get_staging_storage", lambda: object())
    monkeypatch.setattr(embedding_staging, "stage_embeddings", stage)
    assert cli.main(args() + ["--approve-embedding-spend"]) == 0
    output = capsys.readouterr()
    assert json.loads(output.out)["staged"] and output.err == "" and calls == [("fake", 0)]


async def test_s53_t08_storage_semantic_duplicate_is_definite_conflict():
    import httpx

    from app.db.embedding_staging import BoundedStagingStorage
    from app.sync.processing.storage import StorageError, SupabaseStorage

    def duplicate(request):
        return httpx.Response(
            400,
            json={
                "statusCode": "409",
                "error": "Duplicate",
                "message": "The resource already exists",
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(duplicate)) as client:
        adapter = BoundedStagingStorage(
            SupabaseStorage("https://storage.example", "synthetic", client=client)
        )
        with pytest.raises(StorageError) as error:
            await adapter.upload(
                "trusted/generated/path", b"ciphertext", "application/octet-stream"
            )
    assert error.value.status_code == 409


@pytest.mark.parametrize("status", [302, 307])
async def test_s53_t08_upload_redirect_is_not_success(status):
    import httpx

    from app.db.embedding_staging import BoundedStagingStorage
    from app.sync.processing.storage import StorageError, SupabaseStorage

    def redirect(request):
        return httpx.Response(status, headers={"location": "https://other.example/object"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(redirect)) as client:
        adapter = BoundedStagingStorage(
            SupabaseStorage("https://storage.example", "synthetic", client=client)
        )
        with pytest.raises(StorageError):
            await adapter.upload(
                "trusted/generated/path", b"ciphertext", "application/octet-stream"
            )
