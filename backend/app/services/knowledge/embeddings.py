"""Embedding providers. Selected with EMBEDDING_PROVIDER.

local  - ChromaDB's bundled all-MiniLM-L6-v2 ONNX model (384 dims). Runs on this computer,
         costs nothing, works without a Gemini key. The model (~80 MB) is downloaded once on
         first use and cached in the user's home folder.
gemini - Gemini embedding model (GEMINI_EMBEDDING_MODEL). Better for Hindi/Marathi text
         and cross-lingual retrieval; needs GEMINI_API_KEY and network access.

Vectors from different providers are not comparable, so each provider gets its own
Chroma collection. After switching provider, run "Re-index all" in the admin workspace.
"""
from __future__ import annotations

import logging
import threading
from collections import OrderedDict
from functools import lru_cache
from typing import Protocol

from app.core.config import get_settings
from app.core.errors import AppError

logger = logging.getLogger("campuslens.kb")

_QUERY_CACHE_MAX = 256
_query_cache: OrderedDict[tuple[str, str], list[float]] = OrderedDict()
_cache_lock = threading.Lock()


def clear_query_cache() -> None:
    with _cache_lock:
        _query_cache.clear()


def _cached_query(provider_name: str, text: str, fn) -> list[float]:
    key = (provider_name, text)
    with _cache_lock:
        hit = _query_cache.get(key)
        if hit is not None:
            _query_cache.move_to_end(key)
            return hit
    vec = fn(text)
    with _cache_lock:
        _query_cache[key] = vec
        _query_cache.move_to_end(key)
        while len(_query_cache) > _QUERY_CACHE_MAX:
            _query_cache.popitem(last=False)
    return vec


class Embedder(Protocol):
    name: str

    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


class LocalEmbedder:
    name = "local-minilm"

    def __init__(self):
        self._fn = None

    def _get(self):
        if self._fn is None:
            try:
                from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2

                self._fn = ONNXMiniLM_L6_V2()
            except Exception as e:  # import / model download problems
                logger.exception("local embedding model unavailable")
                raise AppError(503, "embedding_unavailable",
                               "The local embedding model could not be loaded. It is downloaded once on first use "
                               f"(about 80 MB); check the internet connection and try again. ({type(e).__name__})")
        return self._fn

    def _run(self, texts: list[str]) -> list[list[float]]:
        try:
            return [list(map(float, v)) for v in self._get()(texts)]
        except AppError:
            raise
        except Exception as e:
            logger.exception("local embedding failed")
            raise AppError(503, "embedding_failed", f"Creating embeddings failed ({type(e).__name__}).")

    def embed_documents(self, texts):
        out = []
        for i in range(0, len(texts), 64):
            out.extend(self._run(texts[i:i + 64]))
        return out

    def embed_query(self, text):
        return _cached_query(self.name, text, lambda t: self._run([t])[0])


class GeminiEmbedder:
    def __init__(self):
        from app.services.gemini_service import get_gemini_service

        self.gemini = get_gemini_service()
        self.name = f"gemini-{get_settings().gemini_embedding_model}"

    def embed_documents(self, texts):
        return self.gemini.embed_texts(texts, task_type="RETRIEVAL_DOCUMENT")

    def embed_query(self, text):
        return _cached_query(
            self.name, text, lambda t: self.gemini.embed_texts([t], task_type="RETRIEVAL_QUERY")[0]
        )


@lru_cache
def get_embedder() -> Embedder:
    provider = get_settings().embedding_provider.strip().lower()
    if provider == "gemini":
        return GeminiEmbedder()
    if provider != "local":
        logger.warning("Unknown EMBEDDING_PROVIDER=%r, using local", provider)
    return LocalEmbedder()
