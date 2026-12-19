"""Embedding backends for retrieval (Step 20).

* ``LocalHashingEmbedder`` — offline, dependency-light (numpy only). Maps tokens into
  a fixed-size vector via feature hashing and L2-normalizes. Stateless, so a query is
  embedded exactly like the corpus without persisting a vocabulary. Good enough for
  prototype semantic-ish (lexical) search and fully runnable with no key/network.
* ``GeminiEmbedder`` — real dense embeddings via the Google Gen AI SDK, used when
  ``embed_backend=gemini``.
"""
from __future__ import annotations

import hashlib
import re
from typing import Protocol

import numpy as np

from claims_intake.common.logging import get_logger
from claims_intake.config import Settings, get_settings

log = get_logger(__name__)

_TOKEN = re.compile(r"[a-z0-9][a-z0-9\-]{1,}")


class Embedder(Protocol):
    name: str
    dim: int
    def embed(self, texts: list[str]) -> np.ndarray: ...


class LocalHashingEmbedder:
    name = "local"

    def __init__(self, dim: int = 512):
        self.dim = dim

    def _vec(self, text: str) -> np.ndarray:
        v = np.zeros(self.dim, dtype=np.float32)
        for tok in _TOKEN.findall(text.lower()):
            h = int(hashlib.md5(tok.encode()).hexdigest(), 16)
            idx = h % self.dim
            sign = 1.0 if (h >> 8) & 1 else -1.0     # signed hashing reduces collisions
            v[idx] += sign
        norm = np.linalg.norm(v)
        return v / norm if norm else v

    def embed(self, texts: list[str]) -> np.ndarray:
        return np.vstack([self._vec(t) for t in texts]) if texts else np.zeros((0, self.dim))


class MiniLmEmbedder:
    """Real semantic embeddings via sentence-transformers (all-MiniLM-L6-v2).

    Runs locally and free (no API key). The model (~90 MB) downloads once from
    Hugging Face on first use, then works offline. Produces 384-dim L2-normalized
    vectors, so cosine similarity == dot product (consistent with the retrieval layer).
    Unlike the local hashing embedder, this captures *meaning* — 'car crash' matches
    'vehicle collision' even with no shared words.
    """
    name = "minilm"

    def __init__(self, model_name: str = "all-MiniLM-L6-v2"):
        from sentence_transformers import SentenceTransformer
        self._model = SentenceTransformer(model_name)
        # method was renamed across sentence-transformers versions; support both
        if hasattr(self._model, "get_embedding_dimension"):
            self.dim = self._model.get_embedding_dimension()
        else:
            self.dim = self._model.get_sentence_embedding_dimension()   # older versions

    def embed(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        vecs = self._model.encode(texts, normalize_embeddings=True,
                                  show_progress_bar=False)
        return np.asarray(vecs, dtype=np.float32)


class GeminiEmbedder:
    name = "gemini"

    def __init__(self, settings: Settings):
        if not settings.gemini_api_key:
            raise RuntimeError("CLAIMS_GEMINI_API_KEY is not set")
        from google import genai
        self._client = genai.Client(api_key=settings.gemini_api_key)
        self._model = settings.gemini_embed_model
        self.dim = 768                                # text-embedding-004 dimensionality

    def embed(self, texts: list[str]) -> np.ndarray:
        out = []
        for t in texts:
            r = self._client.models.embed_content(model=self._model, contents=t)
            out.append(np.asarray(r.embeddings[0].values, dtype=np.float32))
        arr = np.vstack(out) if out else np.zeros((0, self.dim))
        norms = np.linalg.norm(arr, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        return arr / norms


def get_embedder(settings: Settings | None = None) -> Embedder:
    """Return the configured embedder.

    Note: only ``local`` and ``gemini`` provide embeddings. Providers like Groq and
    Ollama are generation-only (no embedding endpoint), so an embed backend set to
    those — or anything unrecognised — falls back to the local embedder, with a note.
    """
    settings = settings or get_settings()
    choice = (settings.embed_backend or "local").lower()
    if choice == "minilm":
        try:
            return MiniLmEmbedder(settings.minilm_model)
        except Exception as e:  # noqa: BLE001 — sentence-transformers missing or model unavailable
            log.warning("MiniLM embedder unavailable (%s); using local embedder. "
                        "Install with: pip install sentence-transformers", e)
            return LocalHashingEmbedder(dim=settings.embed_dim)
    if choice == "gemini":
        try:
            return GeminiEmbedder(settings)
        except Exception:  # noqa: BLE001
            log.warning("Gemini embedder unavailable; using local embedder")
            return LocalHashingEmbedder(dim=settings.embed_dim)
    if choice not in ("local",):
        log.warning("embed_backend '%s' has no embedding endpoint; using local embedder",
                    choice)
    return LocalHashingEmbedder(dim=settings.embed_dim)
