"""Local ChromaDB client with ONNX MiniLM embeddings (no PyTorch).

Uses the new PersistentClient API (Chroma >= 1.0). Imports chromadb lazily so
modules/tests that don't use the real vector store don't pay import cost.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from app.core.config import get_settings


@lru_cache(maxsize=4)
def _client_for_path(path: str):
    """Create (and cache) a persistent Chroma client for one storage path."""
    import chromadb
    from chromadb.config import Settings as ChromaSettings

    return chromadb.PersistentClient(
        path=path,
        settings=ChromaSettings(anonymized_telemetry=False, allow_reset=True),
    )


def _get_client():
    """Return the cached persistent Chroma client using local storage."""
    settings = get_settings()
    chroma_dir = settings.resolved_chroma_dir
    chroma_dir.mkdir(parents=True, exist_ok=True)
    return _client_for_path(str(chroma_dir))


def get_collection(
    name: str | None = None,
    *,
    create: bool = True,
    embedding_function: Any | None = None,
) -> chromadb.Collection:
    """Get or create a Chroma collection with the configured embedding function."""
    client = _get_client()
    settings = get_settings()
    collection_name = name or settings.rag_collection

    if embedding_function is None:
        from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2

        embedding_function = ONNXMiniLM_L6_V2()

    if create:
        return client.get_or_create_collection(
            name=collection_name,
            embedding_function=embedding_function,
            metadata={"hnsw:space": "cosine"},
        )
    return client.get_collection(name=collection_name, embedding_function=embedding_function)


def reset_collection(name: str | None = None, *, embedding_function: Any | None = None) -> None:
    """Delete and recreate a collection (used by tests and re-ingestion)."""
    client = _get_client()
    settings = get_settings()
    collection_name = name or settings.rag_collection
    try:
        client.delete_collection(name=collection_name)
    except Exception:
        pass
    get_collection(name=collection_name, create=True, embedding_function=embedding_function)


def collection_info(name: str | None = None) -> dict[str, Any]:
    """Return basic info about a collection."""
    collection = get_collection(name=name, create=False)
    return {
        "name": collection.name,
        "count": collection.count(),
        "metadata": collection.metadata,
    }