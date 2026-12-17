"""Similarity search over policy chunks with citation support."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.core.config import get_settings
from app.rag.chroma_client import get_collection
from app.rag.embeddings import LocalMiniLM


@dataclass(frozen=True)
class Citation:
    """A single citation linking an answer span to a source chunk."""
    source_file: str
    page_number: int | None
    section_heading: str | None
    chunk_index: int
    text: str
    score: float


@dataclass(frozen=True)
class RetrievalResult:
    """Result of a policy Q&A query."""
    answer: str
    citations: list[Citation]
    query: str
    top_k: int

    @property
    def grounded(self) -> bool:
        return bool(self.citations)


def _format_citation(citation: Citation) -> str:
    """Format a citation for display in the answer."""
    parts = [citation.source_file]
    if citation.page_number is not None:
        parts.append(f"p. {citation.page_number}")
    if citation.section_heading:
        parts.append(f"§ {citation.section_heading}")
    return " · ".join(parts)


def _build_answer_with_citations(
    query: str,
    results: list[dict[str, Any]],
    top_k: int,
) -> tuple[str, list[Citation]]:
    """Construct a grounded answer from retrieved chunks.

    The answer is a direct synthesis of the top chunks. Each sentence
    is attributed to its source chunk via citations.
    """
    if not results:
        return (
            "I could not find relevant information in the HR policies to answer your question.",
            [],
        )

    citations: list[Citation] = []
    used_chunks: list[str] = []

    for i, res in enumerate(results[:top_k]):
        metadata = res.get("metadata", {})
        doc = res.get("document", "")
        score = res.get("distance", 1.0)  # Chroma returns cosine distance

        citation = Citation(
            source_file=metadata.get("source_file", "unknown"),
            page_number=metadata.get("page_number"),
            section_heading=metadata.get("section_heading") or None,
            chunk_index=metadata.get("chunk_index", i),
            text=doc[:500],  # Truncate for display
            score=max(0.0, 1.0 - score),  # Convert cosine distance to similarity
        )
        citations.append(citation)
        used_chunks.append(doc)

    # Simple answer: concatenate the most relevant chunks with citations
    # In a production system, you'd use an LLM to synthesize. Here we just
    # return the top chunks directly with citations.
    answer_parts = []
    for i, chunk in enumerate(used_chunks):
        citation_marker = f" [{i + 1}]"
        # Take first ~300 chars of each chunk
        snippet = chunk[:300].strip()
        if len(chunk) > 300:
            snippet += "..."
        answer_parts.append(f"{snippet}{citation_marker}")

    answer = "\n\n".join(answer_parts)
    return answer, citations


def retrieve_policy_chunks(
    query: str,
    *,
    top_k: int | None = None,
    collection_name: str | None = None,
    embedding_function: Any | None = None,
) -> list[dict[str, Any]]:
    """Retrieve the top-k most similar policy chunks for a query.

    Returns raw Chroma results with documents, metadata, and distances.
    """
    settings = get_settings()
    k = top_k or settings.rag_top_k

    embedding_fn = embedding_function or LocalMiniLM()
    collection = get_collection(name=collection_name, create=False, embedding_function=embedding_fn)
    query_embedding = embedding_fn.embed_query(query)

    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=k,
        include=["documents", "metadatas", "distances"],
    )

    documents = results.get("documents", [[]])[0]
    metadatas = results.get("metadatas", [[]])[0]
    distances = results.get("distances", [[]])[0]

    return [
        {"document": doc, "metadata": meta, "distance": dist}
        for doc, meta, dist in zip(documents, metadatas, distances)
    ]


def answer_policy_question(
    query: str,
    *,
    top_k: int | None = None,
    collection_name: str | None = None,
    embedding_function: Any | None = None,
) -> RetrievalResult:
    """Answer a policy question using RAG with citations.

    This is the main entry point for the /policies/ask endpoint and the
    Employee Relations agent's low-severity auto-answer path.
    """
    k = top_k or get_settings().rag_top_k
    results = retrieve_policy_chunks(
        query,
        top_k=k,
        collection_name=collection_name,
        embedding_function=embedding_function,
    )

    # Drop weak matches so unrelated questions are reported as ungrounded
    # instead of quoting the least-irrelevant policy chunks.
    min_similarity = get_settings().rag_min_similarity
    results = [
        res for res in results if max(0.0, 1.0 - res.get("distance", 1.0)) >= min_similarity
    ]

    answer, citations = _build_answer_with_citations(query, results, k)

    return RetrievalResult(
        answer=answer,
        citations=citations,
        query=query,
        top_k=k,
    )


def format_citations_for_display(citations: list[Citation]) -> list[dict[str, Any]]:
    """Format citations for API response."""
    return [
        {
            "source_file": c.source_file,
            "page_number": c.page_number,
            "section_heading": c.section_heading,
            "chunk_index": c.chunk_index,
            "score": round(c.score, 4),
            "snippet": c.text[:200] + ("..." if len(c.text) > 200 else ""),
        }
        for c in citations
    ]