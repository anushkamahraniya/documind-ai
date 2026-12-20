"""PDF loading and light text cleaning, preserving page numbers."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Page:
    doc_name: str
    page_number: int  # 1-based, as a human reads it
    text: str


_SOFT_HYPHEN = "­"


def clean_text(text: str) -> str:
    """Normalise raw PDF text without changing its meaning."""
    text = text.replace(_SOFT_HYPHEN, "")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # Re-join words hyphenated across a line break: "embed-\nding" -> "embedding".
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)
    # Squash extra spaces and blank lines.
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def load_pdf(path: str | Path) -> list[Page]:
    """Extract cleaned text from every non-empty page of a PDF."""
    import pymupdf  # imported lazily so pure-text helpers work without PyMuPDF

    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"PDF not found: {path}")
    if path.suffix.lower() != ".pdf":
        raise ValueError(f"Expected a .pdf file, got: {path.name}")

    pages: list[Page] = []
    with pymupdf.open(path) as doc:
        for page_number, page in enumerate(doc, start=1):
            text = clean_text(page.get_text("text"))
            if text:  # skip blank / image-only pages (no OCR in the baseline)
                pages.append(Page(doc_name=path.name, page_number=page_number, text=text))
    return pages
