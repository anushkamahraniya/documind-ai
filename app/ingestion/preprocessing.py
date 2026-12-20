"""Text clean-up between parsing and chunking."""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter

from app.ingestion.schemas import Block, FileType, ParsedDocument

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")  # keeps \t and \n
_PAGE_NUMBER = re.compile(r"^(page\s*)?#(\s*(of|/)\s*#)?$")


def normalize_text(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)  # ligatures, full-width chars, nbsp -> canonical forms
    text = text.replace("­", "").replace("\r\n", "\n").replace("\r", "\n")
    text = _CONTROL.sub("", text)
    text = re.sub(r"(\w)-\n([a-z])", r"\1\2", text)  # "embed-\nding" -> "embedding"
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _line_key(line: str) -> str:
    """Compare lines ignoring case and digits, so 'Page 3 of 9' matches 'Page 4 of 9'."""
    return re.sub(r"\d+", "#", line.strip().lower())


def remove_repeating_edge_lines(
    pages: list[str], edge_lines: int = 2, min_fraction: float = 0.5, min_pages: int = 2
) -> list[str]:
    """Drop headers/footers: lines near the top/bottom that repeat on many pages."""
    if len(pages) < min_pages:
        return pages

    def edge_indices(lines: list[str]) -> list[int]:
        nonempty = [i for i, line in enumerate(lines) if line.strip()]
        return sorted(set(nonempty[:edge_lines] + nonempty[-edge_lines:]))

    split_pages = [p.split("\n") for p in pages]
    counts: Counter[str] = Counter()
    for lines in split_pages:
        counts.update({_line_key(lines[i]) for i in edge_indices(lines)})

    threshold = max(2, math.ceil(min_fraction * len(pages)))
    repeated = {key for key, n in counts.items() if n >= threshold}

    cleaned = []
    for lines in split_pages:
        drop = {
            i
            for i in edge_indices(lines)
            if _line_key(lines[i]) in repeated or _PAGE_NUMBER.match(_line_key(lines[i]))
        }
        cleaned.append("\n".join(line for i, line in enumerate(lines) if i not in drop))
    return cleaned


def unwrap_lines(text: str) -> str:
    """Join hard-wrapped lines inside a paragraph; keep blank-line paragraph breaks."""
    return re.sub(r"(?<!\n)\n(?!\n)", " ", text)


def clean_document(doc: ParsedDocument) -> ParsedDocument:
    texts = [normalize_text(b.text) for b in doc.blocks]
    if doc.file_type is FileType.PDF:  # one block per page
        texts = remove_repeating_edge_lines(texts)
        texts = [unwrap_lines(t).strip() for t in texts]
    blocks = [Block(t, b.page, b.section) for t, b in zip(texts, doc.blocks) if t]
    return ParsedDocument(doc.file_type, blocks, title=doc.title, num_pages=doc.num_pages)
