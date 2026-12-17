"""PDF extraction, chunking and Chroma ingestion for HR policy documents."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pypdf
from pypdf.errors import PdfReadError

from app.core.config import get_settings
from app.rag.chroma_client import get_collection, reset_collection


@dataclass(frozen=True)
class PolicyChunk:
    """A single text chunk with source metadata."""
    text: str
    source_file: str
    page_number: int | None
    section_heading: str | None
    chunk_index: int


@dataclass(frozen=True)
class IngestionResult:
    """Result of ingesting a policy directory."""
    documents_processed: int
    chunks_created: int
    errors: list[str]


def extract_pdf_text(pdf_path: Path) -> list[tuple[int, str]]:
    """Extract text from a PDF, returning (page_number, text) pairs.

    Page numbers are 1-indexed. Empty pages are skipped.
    """
    try:
        reader = pypdf.PdfReader(str(pdf_path))
    except PdfReadError as exc:
        raise ValueError(f"Cannot read {pdf_path.name}: {exc}") from exc

    pages: list[tuple[int, str]] = []
    for i, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        text = text.strip()
        if text:
            pages.append((i, text))
    return pages


def _normalize_whitespace(text: str) -> str:
    """Collapse runs of whitespace while preserving paragraph breaks."""
    text = re.sub(r"\r\n?", "\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _split_into_sections(page_text: str) -> list[tuple[str | None, str]]:
    """Split page text into (heading, body) pairs.

    Headings are lines that look like section headers (numbered or ALL CAPS).
    Returns a list where the first element may have heading=None for preamble.
    """
    lines = page_text.split("\n")
    sections: list[tuple[str | None, str]] = []
    current_heading: str | None = None
    current_body: list[str] = []

    heading_pattern = re.compile(r"^(\d+\.\d+\s+.+|[A-Z][A-Z\s]{3,}:?)$")

    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        if heading_pattern.match(stripped):
            if current_body:
                sections.append((current_heading, "\n".join(current_body).strip()))
            current_heading = stripped.rstrip(":")
            current_body = []
        else:
            current_body.append(line)

    if current_body:
        sections.append((current_heading, "\n".join(current_body).strip()))

    # If no headings found, treat whole page as one section
    if not sections:
        sections.append((None, page_text))

    return sections


def chunk_policy_text(
    pages: list[tuple[int, str]],
    *,
    max_chars: int = 1000,
    overlap: int = 150,
) -> list[PolicyChunk]:
    """Split extracted PDF pages into overlapping chunks with metadata.

    Each chunk preserves the source file (added later), page number,
    and the nearest section heading.
    """
    chunks: list[PolicyChunk] = []
    chunk_index = 0

    for page_num, page_text in pages:
        normalized = _normalize_whitespace(page_text)
        sections = _split_into_sections(normalized)

        for heading, body in sections:
            if len(body) <= max_chars:
                chunks.append(
                    PolicyChunk(
                        text=body,
                        source_file="",  # filled in by caller
                        page_number=page_num,
                        section_heading=heading,
                        chunk_index=chunk_index,
                    )
                )
                chunk_index += 1
            else:
                # Sliding window over long sections
                start = 0
                while start < len(body):
                    end = min(start + max_chars, len(body))
                    # Try to break at a sentence boundary
                    if end < len(body):
                        last_period = body.rfind(". ", start, end)
                        if last_period > start + max_chars // 2:
                            end = last_period + 1
                    chunk_text = body[start:end].strip()
                    if chunk_text:
                        chunks.append(
                            PolicyChunk(
                                text=chunk_text,
                                source_file="",
                                page_number=page_num,
                                section_heading=heading,
                                chunk_index=chunk_index,
                            )
                        )
                        chunk_index += 1
                    if end >= len(body):
                        break
                    start = max(0, end - overlap)

    return chunks


def _build_chunk_metadata(chunk: PolicyChunk, policy_title: str, policy_version: str) -> dict[str, Any]:
    """Build Chroma metadata dict for a chunk."""
    return {
        "source_file": chunk.source_file,
        "page_number": chunk.page_number,
        "section_heading": chunk.section_heading or "",
        "chunk_index": chunk.chunk_index,
        "policy_title": policy_title,
        "policy_version": policy_version,
    }


def ingest_policy_pdfs(
    policy_dir: Path | None = None,
    *,
    reset: bool = False,
    collection_name: str | None = None,
    embedding_function: Any | None = None,
) -> IngestionResult:
    """Ingest all PDFs in the policy directory into Chroma.

    Args:
        policy_dir: Directory containing policy PDFs. Defaults to config value.
        reset: If True, delete the collection before ingesting.
        collection_name: Optional collection override (useful for tests).
        embedding_function: Optional embedding function override.

    Returns:
        IngestionResult with counts and any errors.
    """
    settings = get_settings()
    target_dir = policy_dir or settings.resolved_policy_dir

    if not target_dir.exists():
        return IngestionResult(
            documents_processed=0,
            chunks_created=0,
            errors=[f"Policy directory not found: {target_dir}"],
        )

    pdf_files = list(target_dir.glob("*.pdf"))
    if not pdf_files:
        return IngestionResult(
            documents_processed=0,
            chunks_created=0,
            errors=[f"No PDF files found in {target_dir}"],
        )

    if embedding_function is not None:
        embedding_fn = embedding_function
    else:
        from app.rag.embeddings import LocalMiniLM

        embedding_fn = LocalMiniLM()
    if reset:
        reset_collection(name=collection_name, embedding_function=embedding_fn)

    collection = get_collection(name=collection_name, embedding_function=embedding_fn)

    total_chunks = 0
    processed = 0
    errors: list[str] = []

    for pdf_path in pdf_files:
        try:
            pages = extract_pdf_text(pdf_path)
            if not pages:
                errors.append(f"{pdf_path.name}: no extractable text")
                continue

            # Use filename and a simple title/version from the first page
            first_page_text = pages[0][1] if pages else ""
            title_match = re.search(r"^(.+?)\n", first_page_text)
            policy_title = title_match.group(1).strip() if title_match else pdf_path.stem
            policy_version = "1.0"  # Could be extracted from PDF metadata

            chunks = chunk_policy_text(pages)
            chunks = [
                PolicyChunk(
                    text=chunk.text,
                    source_file=pdf_path.name,
                    page_number=chunk.page_number,
                    section_heading=chunk.section_heading,
                    chunk_index=chunk.chunk_index,
                )
                for chunk in chunks
            ]

            texts = [c.text for c in chunks]
            embeddings = embedding_fn.embed_documents(texts)
            metadatas = [_build_chunk_metadata(c, policy_title, policy_version) for c in chunks]
            ids = [f"{pdf_path.stem}-{c.chunk_index}" for c in chunks]

            collection.add(
                documents=texts,
                embeddings=embeddings,
                metadatas=metadatas,
                ids=ids,
            )
            total_chunks += len(chunks)
            processed += 1

        except Exception as exc:  # noqa: BLE001 - capture per-file errors
            errors.append(f"{pdf_path.name}: {exc}")

    return IngestionResult(
        documents_processed=processed,
        chunks_created=total_chunks,
        errors=errors,
    )


def reingest_all() -> IngestionResult:
    """Convenience function to wipe and re-ingest all policies."""
    return ingest_policy_pdfs(reset=True)