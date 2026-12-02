"""S52 keyless preview command boundaries."""

import json
from dataclasses import asdict
from uuid import uuid4

import pytest

from app import cli
from app.core import embeddings


@pytest.mark.parametrize(
    "provider,cls", [("fake", embeddings.FakeEmbeddings), ("gemini", embeddings.GeminiEmbeddings)]
)
def test_s52_t01_keyless_description(provider, cls, monkeypatch):
    actual = cls().identity if provider == "fake" else cls("synthetic").identity

    def forbidden(*args, **kwargs):
        pytest.fail("preview constructed adapter")

    monkeypatch.setattr(cls, "__init__", forbidden)
    assert embeddings.describe_embeddings(provider) == actual
    assert "synthetic" not in json.dumps(asdict(actual))


@pytest.mark.parametrize(
    "flag,value",
    [
        ("--max-chunks", "0"),
        ("--max-chunks", "501"),
        ("--max-bytes", "-1"),
        ("--max-bytes", "10485761"),
    ],
)
def test_s52_t04_cli_rejects_bounds(flag, value):
    with pytest.raises(SystemExit) as error:
        cli.main(
            [
                "embedding-backfill-preview",
                "--user-id",
                str(uuid4()),
                "--target-provider",
                "gemini",
                flag,
                value,
            ]
        )
    assert error.value.code == 2


def test_s52_t08_registered(capsys):
    assert cli.main(["--help"]) == 0
    assert "embedding-backfill-preview" in capsys.readouterr().out


@pytest.mark.parametrize("failure", [False, True])
def test_s52_t08_cli_output_and_sanitized_failure(monkeypatch, capsys, failure):
    from contextlib import asynccontextmanager

    import psycopg

    from app.db import embedding_preview

    calls = []

    @asynccontextmanager
    async def connection():
        yield object()

    async def connect(*args, **kwargs):
        calls.append(kwargs)
        return connection()

    async def build(*args, **kwargs):
        if failure:
            raise RuntimeError("PRIVATE_DATABASE_URL_PASSWORD")
        return {"advisory_only": True, "execution_supported": False, "candidates": []}

    monkeypatch.setattr(psycopg.AsyncConnection, "connect", connect)
    monkeypatch.setattr(embedding_preview, "build_preview", build)
    code = cli.main(
        ["embedding-backfill-preview", "--user-id", str(uuid4()), "--target-provider", "gemini"]
    )
    output = capsys.readouterr()
    assert calls[0]["options"] == "-c statement_timeout=5000"
    if failure:
        assert code == 1 and not output.out
        assert (
            output.err
            == "Preview unavailable. Check account, course, limits and database access.\n"
        )
    else:
        assert code == 0 and not output.err
        assert json.loads(output.out)["advisory_only"]
    assert "PRIVATE_DATABASE_URL_PASSWORD" not in output.out + output.err


@pytest.mark.parametrize(
    "chunks,byte_limit", [(True, 1), (1, False), (0, 1), (501, 1), (1, 10485761)]
)
def test_s52_t04_direct_bounds(chunks, byte_limit):
    from app.db.embedding_preview import PreviewError, PreviewLimits

    with pytest.raises(PreviewError):
        PreviewLimits(chunks, byte_limit)
