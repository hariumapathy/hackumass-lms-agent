"""S50 provider/vector contract: mocked service only, never real embeddings."""

import math
from dataclasses import FrozenInstanceError, replace

import pytest
import respx

from app.core.embeddings import (
    EMBEDDING_DIM,
    EmbeddingsConfigError,
    FakeEmbeddings,
    GeminiEmbeddings,
    to_pgvector,
)


def vector():
    return [1.0] + [0.0] * (EMBEDDING_DIM - 1)


def test_s50_t01_identity_is_immutable_secret_independent_and_configuration_specific():
    a = GeminiEmbeddings("synthetic-key-a", max_retries=0).identity
    b = GeminiEmbeddings("synthetic-key-b", max_retries=4).identity
    assert a == b and a.fingerprint == b.fingerprint
    assert FakeEmbeddings().identity.fingerprint != a.fingerprint
    assert "synthetic-key" not in repr(a)
    assert a.task == "default-omitted"
    with pytest.raises(FrozenInstanceError):
        a.model = "changed"  # pyright: ignore[reportAttributeAccessIssue]
    for change in [
        {"model": "new-model"},
        {"dimensions": 768},
        {"task": "retrieval-query"},
        {"normalization": "new-normalization"},
    ]:
        assert replace(a, **change).fingerprint != a.fingerprint


@pytest.mark.parametrize(
    "bad",
    [
        [],
        [1.0],
        [math.nan] + [0.0] * 1535,
        [math.inf] + [0.0] * 1535,
        [0.0] * 1536,
        [2.0] + [0.0] * 1535,
        [True] + [0.0] * 1535,
    ],
)
def test_s50_t03_invalid_vectors_never_serialize(bad):
    with pytest.raises(EmbeddingsConfigError):
        to_pgvector(bad)


@pytest.mark.parametrize(
    "data",
    [
        [{"embedding": [1.0]}],
        [{"embedding": [math.nan] + [0.0] * 1535}],
        [{"embedding": [0.0] * 1536}],
        [{"embedding": [True] + [0.0] * 1535}],
        [{"embedding": vector(), "index": True}],
        [{"embedding": vector(), "index": 1}],
        [{"embedding": vector(), "index": 0}, {"embedding": vector(), "index": 0}],
    ],
)
async def test_s50_t02_provider_response_is_validated_without_private_error_text(data):
    with respx.mock as router:
        # json.dumps rejects NaN only in HTTPX's strict encoder; raw body exercises a bad service.
        import json

        router.post(f"{GeminiEmbeddings.base_url}/embeddings").respond(
            content=json.dumps({"data": data}), headers={"content-type": "application/json"}
        )
        with pytest.raises(EmbeddingsConfigError) as error:
            await GeminiEmbeddings("synthetic-key").embed(["synthetic private input"])
    assert "private input" not in str(error.value) and "synthetic-key" not in str(error.value)


async def test_s50_t02_mixed_or_duplicate_indices_cannot_reorder_inputs():
    with respx.mock as router:
        route = router.post(f"{GeminiEmbeddings.base_url}/embeddings")
        for data in [
            [{"embedding": vector(), "index": 0}, {"embedding": vector()}],
            [{"embedding": vector(), "index": 0}, {"embedding": vector(), "index": 0}],
        ]:
            route.respond(json={"data": data})
            with pytest.raises(EmbeddingsConfigError):
                await GeminiEmbeddings("synthetic-key").embed(["first", "second"])


async def test_s50_t02_valid_indexed_outputs_preserve_input_order():
    with respx.mock as router:
        router.post(f"{GeminiEmbeddings.base_url}/embeddings").respond(
            json={
                "data": [
                    {"embedding": [0.0, 2.0] + [0.0] * 1534, "index": 1},
                    {"embedding": [3.0] + [0.0] * 1535, "index": 0},
                ]
            }
        )
        first, second = await GeminiEmbeddings("synthetic-key").embed(["first", "second"])
    assert first[0] == 1 and second[1] == 1


@pytest.mark.parametrize("extra", [False, True])
async def test_s50_t04_bad_query_vectors_keep_fulltext_fallback(extra):
    from contextlib import asynccontextmanager
    from uuid import uuid4

    from app.agent.tools.db_source import DbToolData

    class Bad(FakeEmbeddings):
        async def embed(self, texts):
            return [vector(), vector()] if extra else [[0.0] * 1536]

    @asynccontextmanager
    async def unused():
        yield None

    source = DbToolData(uuid4(), unused, embedder=Bad())
    assert await source._embed("synthetic private question") is None


async def test_s50_t02_tiny_finite_provider_vector_normalizes_without_underflow():
    with respx.mock as router:
        router.post(f"{GeminiEmbeddings.base_url}/embeddings").respond(
            json={"data": [{"embedding": [1e-300] + [0.0] * 1535}]}
        )
        [vec] = await GeminiEmbeddings("synthetic-key").embed(["synthetic input"])
    assert vec[0] == 1 and math.hypot(*vec) == 1


async def test_s50_t02_finite_components_with_overflowing_norm_fail_safely():
    with respx.mock as router:
        router.post(f"{GeminiEmbeddings.base_url}/embeddings").respond(
            json={"data": [{"embedding": [1e308] * 1536}]}
        )
        with pytest.raises(EmbeddingsConfigError):
            await GeminiEmbeddings("synthetic-key").embed(["synthetic input"])


async def test_s50_t04_per_batch_count_drift_cannot_shift_input_output_pairing():
    from app.sync.processing.process import _embed

    class Drift(FakeEmbeddings):
        calls = 0

        async def embed(self, texts):
            self.calls += 1
            return [vector()] * (99 if self.calls == 1 else 2)

    provider = Drift()
    with pytest.raises(EmbeddingsConfigError):
        await _embed(provider, ["synthetic input"] * 101)
    assert provider.calls == 1
