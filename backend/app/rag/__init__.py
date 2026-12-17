"""RAG package for local policy search."""

from app.rag.chroma_client import get_collection, reset_collection, collection_info
from app.rag.embeddings import LocalMiniLM, get_embedding_function, embed_texts, embed_query
from app.rag.ingest import (
    PolicyChunk,
    IngestionResult,
    extract_pdf_text,
    chunk_policy_text,
    ingest_policy_pdfs,
    reingest_all,
)
from app.rag.retriever import (
    Citation,
    RetrievalResult,
    retrieve_policy_chunks,
    answer_policy_question,
    format_citations_for_display,
)

__all__ = [
    # chroma_client
    "get_collection",
    "reset_collection",
    "collection_info",
    # embeddings
    "LocalMiniLM",
    "get_embedding_function",
    "embed_texts",
    "embed_query",
    # ingest
    "PolicyChunk",
    "IngestionResult",
    "extract_pdf_text",
    "chunk_policy_text",
    "ingest_policy_pdfs",
    "reingest_all",
    # retriever
    "Citation",
    "RetrievalResult",
    "retrieve_policy_chunks",
    "answer_policy_question",
    "format_citations_for_display",
]