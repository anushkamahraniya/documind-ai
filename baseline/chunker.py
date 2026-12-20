"""Fixed-size, overlapping, page-aware chunking."""

from __future__ import annotations

from dataclasses import dataclass

from baseline.loader import Page


@dataclass(frozen=True)
class Chunk:
    chunk_id: str  # "<doc>:p<page>:c<index>"; stable and human-readable
    doc_name: str
    page_number: int
    text: str


def chunk_pages(pages: list[Page], chunk_size: int = 200, overlap: int = 40) -> list[Chunk]:
    """Split each page into overlapping windows of words.

    Chunks never cross pages, so each one cites exactly one page.
    """
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if not 0 <= overlap < chunk_size:
        raise ValueError("overlap must satisfy 0 <= overlap < chunk_size")

    step = chunk_size - overlap
    chunks: list[Chunk] = []
    for page in pages:
        words = page.text.split()
        for index, start in enumerate(range(0, len(words), step)):
            window = words[start : start + chunk_size]
            chunks.append(
                Chunk(
                    chunk_id=f"{page.doc_name}:p{page.page_number}:c{index}",
                    doc_name=page.doc_name,
                    page_number=page.page_number,
                    text=" ".join(window),
                )
            )
            if start + chunk_size >= len(words):
                break  # this window reached the end of the page
    return chunks
