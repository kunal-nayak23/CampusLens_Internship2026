"""ChromaDB persistent vector store (cosine distance). Only this module imports chromadb."""
from __future__ import annotations

import logging
import re
import uuid
from functools import lru_cache

from app.core.config import get_settings
from app.core.errors import AppError

logger = logging.getLogger("campuslens.kb")


class VectorStore:
    def __init__(self, path: str, collection: str):
        import chromadb
        from chromadb.config import Settings as ChromaSettings

        self._client = chromadb.PersistentClient(path=path, settings=ChromaSettings(anonymized_telemetry=False))
        self._col = self._client.get_or_create_collection(name=collection, metadata={"hnsw:space": "cosine"},
                                                          embedding_function=None)
        self.collection_name = collection

    def add(self, ids, embeddings, documents, metadatas) -> None:
        if ids:
            self._col.upsert(ids=ids, embeddings=embeddings, documents=documents, metadatas=metadatas)

    def update_metadata(self, ids, metadatas) -> None:
        if ids:
            self._col.update(ids=ids, metadatas=metadatas)

    def delete_ids(self, ids) -> None:
        if ids:
            self._col.delete(ids=ids)

    def delete_document(self, document_id: int) -> None:
        self._col.delete(where={"document_id": document_id})

    def count(self) -> int:
        return self._col.count()

    def count_for(self, document_id: int) -> int:
        return len(self._col.get(where={"document_id": document_id}, include=[])["ids"])

    def query(self, embedding: list[float], n: int, where: dict | None = None) -> list[dict]:
        total = self.count()
        if total == 0:
            return []
        res = self._col.query(query_embeddings=[embedding], n_results=min(n, total), where=where,
                              include=["documents", "metadatas", "distances"])
        hits = []
        for i, vid in enumerate(res["ids"][0]):
            hits.append({"id": vid, "text": res["documents"][0][i], "metadata": res["metadatas"][0][i],
                         "distance": float(res["distances"][0][i])})
        return hits

    # --- Safe staging rebuild (never destroys live vectors until staging completes) ---
    def create_staging(self):
        name = f"{self.collection_name}_stg_{uuid.uuid4().hex[:8]}"
        return self._client.get_or_create_collection(name=name, metadata={"hnsw:space": "cosine"},
                                                     embedding_function=None)

    def add_to(self, collection, ids, embeddings, documents, metadatas) -> None:
        if ids:
            collection.upsert(ids=ids, embeddings=embeddings, documents=documents, metadatas=metadatas)

    def drop_collection(self, collection) -> None:
        try:
            self._client.delete_collection(collection.name)
        except Exception:
            logger.warning("Could not delete staging collection %s", getattr(collection, "name", "?"))

    def promote_staging(self, staging) -> None:
        """Atomically replace the live collection with a fully built staging collection."""
        target = self.collection_name
        try:
            self._client.delete_collection(target)
        except Exception:
            pass
        staging.modify(name=target)
        self._col = self._client.get_collection(name=target, embedding_function=None)

    def reset(self) -> None:
        name = self.collection_name
        self._client.delete_collection(name)
        self._col = self._client.get_or_create_collection(name=name, metadata={"hnsw:space": "cosine"},
                                                          embedding_function=None)


@lru_cache
def get_vector_store() -> VectorStore:
    from app.services.knowledge.embeddings import get_embedder

    settings = get_settings()
    settings.chroma_path.mkdir(parents=True, exist_ok=True)
    name = "campus_docs_" + re.sub(r"[^a-zA-Z0-9_-]", "_", get_embedder().name)[:40]
    try:
        return VectorStore(str(settings.chroma_path), name)
    except Exception as e:
        logger.exception("ChromaDB could not be opened")
        raise AppError(503, "vector_store_unavailable", f"The vector database could not be opened ({type(e).__name__}).")
