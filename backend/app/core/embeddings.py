"""Embedding providers (S12 interface; used first by the S03 seed loader).

- `FakeEmbeddings`: deterministic vectors from a hash of the text (tests, CI, quick local seed).
- `GeminiEmbeddings` (default): `gemini-embedding-001` through Google's OpenAI-compatible endpoint
  at 1536 dims, L2-normalized (Google only pre-normalizes 3072-dim output).
Never mix providers in one database: switching provider means re-embedding everything.
S50 validates vectors; S51 persists and filters identity; S52 previews legacy backfill.
"""

import asyncio
import hashlib
import json
import math
import random
from dataclasses import asdict, dataclass
from typing import Protocol

import httpx

from app.core.settings import Settings, get_settings

EMBEDDING_DIM = 1536
BATCH_SIZE = 100


class EmbeddingsConfigError(RuntimeError):
    """Provider misconfigured (e.g. missing API key). Raised before anything is written."""


@dataclass(frozen=True)
class EmbeddingIdentity:
    """Effective vector-space metadata only; never client, credential or retry settings."""

    provider: str
    model: str
    adapter: str
    dimensions: int
    task: str = "default-omitted"
    normalization: str = "l2-hypot-v1"

    @property
    def fingerprint(self) -> str:
        raw = json.dumps(asdict(self), sort_keys=True, separators=(",", ":"))
        return "embedding-v1:" + hashlib.sha256(raw.encode()).hexdigest()


def _numeric_vector(vec: list[float], dimensions: int) -> None:
    if (
        not isinstance(vec, list)
        or len(vec) != dimensions
        or dimensions <= 0
        or any(isinstance(x, bool) or not isinstance(x, (int, float)) for x in vec)
    ):
        raise EmbeddingsConfigError("Embedding vector shape or numeric values are invalid.")
    try:
        if not all(math.isfinite(x) for x in vec):
            raise EmbeddingsConfigError("Embedding vector values must be finite.")
    except (OverflowError, TypeError, ValueError):
        raise EmbeddingsConfigError("Embedding vector numeric values are invalid.") from None


def validate_vectors(vectors: list[list[float]], count: int) -> None:
    """Provider-independent persistence contract, checked before upload or SQL publication."""
    if not isinstance(vectors, list) or len(vectors) != count:
        raise EmbeddingsConfigError("Embedding output count does not match input count.")
    for vec in vectors:
        _numeric_vector(vec, EMBEDDING_DIM)
        norm = math.hypot(*vec)
        if not math.isfinite(norm) or not math.isclose(norm, 1.0, rel_tol=1e-5, abs_tol=1e-7):
            raise EmbeddingsConfigError("Embedding output must be a normalized nonzero vector.")


class EmbeddingProvider(Protocol):
    name: str
    dim: int

    @property
    def identity(self) -> EmbeddingIdentity: ...

    async def embed(self, texts: list[str]) -> list[list[float]]: ...


def require_identity(provider: EmbeddingProvider, identity: EmbeddingIdentity) -> None:
    """Never label generated vectors using a later, changed provider configuration."""
    if provider.identity != identity:
        raise EmbeddingsConfigError("Embedding configuration changed while preparing content.")


def _normalize(vec: list[float]) -> list[float]:
    _numeric_vector(vec, len(vec))
    norm = math.hypot(*vec)
    if not math.isfinite(norm) or norm <= 0:
        raise EmbeddingsConfigError("Embedding output cannot be normalized.")
    return [x / norm for x in vec]


class FakeEmbeddings:
    """Same text -> same vector; 1536 dims; unit length. No network."""

    name = "fake"
    model = "sha256-gauss-py-v1"
    adapter = "local"
    dim = EMBEDDING_DIM

    @property
    def identity(self) -> EmbeddingIdentity:
        return EmbeddingIdentity(self.name, self.model, self.adapter, self.dim)

    def embed_one(self, text: str) -> list[float]:
        seed = int.from_bytes(hashlib.sha256(text.encode("utf-8")).digest()[:8], "big")
        rng = random.Random(seed)
        return _normalize([rng.gauss(0.0, 1.0) for _ in range(self.dim)])

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_one(t) for t in texts]


class GeminiEmbeddings:
    name = "gemini"
    dim = EMBEDDING_DIM
    base_url = "https://generativelanguage.googleapis.com/v1beta/openai"
    model = "gemini-embedding-001"

    def __init__(
        self, api_key: str, client: httpx.AsyncClient | None = None, max_retries: int = 4
    ) -> None:
        self._key = api_key
        self._client = client
        self._max_retries = max_retries

    @property
    def identity(self) -> EmbeddingIdentity:
        # Current request omits task_type; don't describe a retrieval-specific task we don't send.
        return EmbeddingIdentity(self.name, self.model, self.base_url, self.dim)

    async def _post(self, client: httpx.AsyncClient, batch: list[str]) -> list[list[float]]:
        delay = 1.0
        for attempt in range(self._max_retries + 1):
            resp = await client.post(
                f"{self.base_url}/embeddings",
                headers={"Authorization": f"Bearer {self._key}"},
                json={"model": self.model, "input": batch, "dimensions": self.dim},
                timeout=60,
            )
            if resp.status_code == 429 or resp.status_code >= 500:
                if attempt == self._max_retries:
                    resp.raise_for_status()
                await asyncio.sleep(delay)
                delay *= 2
                continue
            resp.raise_for_status()
            try:
                payload = resp.json()
            except ValueError:
                raise EmbeddingsConfigError("Embedding response is not valid JSON.") from None
            data = payload.get("data") if isinstance(payload, dict) else None
            if (
                not isinstance(data, list)
                or len(data) != len(batch)
                or not all(isinstance(d, dict) for d in data)
            ):
                raise EmbeddingsConfigError("Embedding response count or structure is invalid.")
            indexed = ["index" in d for d in data]
            if any(indexed):
                indices = [d.get("index") for d in data]
                if (
                    not all(indexed)
                    or any(type(i) is not int for i in indices)
                    or sorted(indices) != list(range(len(batch)))
                ):
                    raise EmbeddingsConfigError("Embedding response indices are invalid.")
                data = sorted(data, key=lambda d: d["index"])
            out = []
            for d in data:
                vec = d.get("embedding")
                _numeric_vector(vec, self.dim)
                out.append(_normalize(vec))
            validate_vectors(out, len(batch))
            return out
        raise RuntimeError("unreachable")

    async def embed(self, texts: list[str]) -> list[list[float]]:
        client = self._client or httpx.AsyncClient()
        try:
            out: list[list[float]] = []
            for i in range(0, len(texts), BATCH_SIZE):
                out.extend(await self._post(client, texts[i : i + BATCH_SIZE]))
            return out
        finally:
            if self._client is None:
                await client.aclose()


def describe_embeddings(provider: str) -> EmbeddingIdentity:
    """Default adapter metadata only: no instance, credentials or network client."""
    if provider == "fake":
        return EmbeddingIdentity(
            FakeEmbeddings.name, FakeEmbeddings.model, FakeEmbeddings.adapter, FakeEmbeddings.dim
        )
    if provider == "gemini":
        return EmbeddingIdentity(
            GeminiEmbeddings.name,
            GeminiEmbeddings.model,
            GeminiEmbeddings.base_url,
            GeminiEmbeddings.dim,
        )
    raise EmbeddingsConfigError("Unsupported embedding preview target.")


def get_embeddings(settings: Settings | None = None, *, max_retries: int = 4) -> EmbeddingProvider:
    settings = settings or get_settings()
    if settings.embeddings_provider == "fake":
        return FakeEmbeddings()
    if settings.embeddings_provider == "gemini":
        if settings.gemini_api_key is None or not settings.gemini_api_key.get_secret_value():
            raise EmbeddingsConfigError(
                "EMBEDDINGS_PROVIDER=gemini needs GEMINI_API_KEY in .env "
                "(or set EMBEDDINGS_PROVIDER=fake for local testing)."
            )
        return GeminiEmbeddings(settings.gemini_api_key.get_secret_value(), max_retries=max_retries)
    raise EmbeddingsConfigError(
        f"EMBEDDINGS_PROVIDER={settings.embeddings_provider} is not supported yet (use gemini/fake)"
    )


def to_pgvector(vec: list[float]) -> str:
    """Text form accepted by `%s::extensions.vector`."""
    validate_vectors([vec], 1)
    return "[" + ",".join(f"{x:.7g}" for x in vec) + "]"
