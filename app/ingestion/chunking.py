"""Three ways to split a document into chunks: fixed-size, sentence-aware and semantic.

Each one returns chunks that remember their pages and section. Size is counted
in words unless you pass another length_fn.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from app.ingestion.schemas import Block, Chunk, ChunkStrategy, ParsedDocument

LengthFn = Callable[[str], int]
EmbedFn = Callable[[list[str]], np.ndarray]


def word_count(text: str) -> int:
    return len(text.split())


# --- Sentence splitting ------------------------------------------------------

# A sentence ends at . ! or ? followed by a space and a capital, digit, quote or bracket.
_BOUNDARY = re.compile(r"(?<=[.!?])\s+(?=[\"'(\[]?[A-Z0-9])")
_ABBREVIATIONS = {
    "mr", "mrs", "ms", "dr", "prof", "sr", "jr", "st", "vs", "etc",
    "e.g", "i.e", "fig", "eq", "no", "al", "approx", "dept", "inc", "ltd",
}


def split_sentences(text: str) -> list[str]:
    """Simple rule-based splitter. A line break always ends a sentence."""
    sentences: list[str] = []
    for paragraph in re.split(r"\n+", text):
        paragraph = paragraph.strip()
        start = 0
        for match in _BOUNDARY.finditer(paragraph):
            candidate = paragraph[start : match.start()]
            last_word = candidate.rsplit(None, 1)[-1].rstrip(".").lower() if candidate.strip() else ""
            if last_word in _ABBREVIATIONS or (len(last_word) == 1 and last_word.isalpha()):
                continue  # "Dr. Smith", "e.g. This", "J. Doe"
            sentences.append(candidate.strip())
            start = match.end()
        tail = paragraph[start:].strip()
        if tail:
            sentences.append(tail)
    return [s for s in sentences if s]


# --- Shared helpers ----------------------------------------------------------


@dataclass
class _Unit:
    text: str
    page: int | None
    section: str | None
    size: int


def _check_sizes(chunk_size: int, overlap: int) -> None:
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if not 0 <= overlap < chunk_size:
        raise ValueError("overlap must satisfy 0 <= overlap < chunk_size")


def _sentence_units(blocks: list[Block], max_size: int, length_fn: LengthFn) -> list[_Unit]:
    units: list[_Unit] = []
    for block in blocks:
        for sentence in split_sentences(block.text):
            if length_fn(sentence) <= max_size:
                pieces = [sentence]
            else:  # a "sentence" longer than a chunk (e.g. a table): split by words
                words = sentence.split()
                pieces = [" ".join(words[i : i + max_size]) for i in range(0, len(words), max_size)]
            units.extend(_Unit(p, block.page, block.section, length_fn(p)) for p in pieces)
    return units


def _make_chunk(index: int, units: list[_Unit], strategy: ChunkStrategy) -> Chunk:
    pages = [u.page for u in units if u.page is not None]
    text = " ".join(u.text for u in units)
    return Chunk(
        chunk_index=index,
        text=text,
        page_start=min(pages) if pages else None,
        page_end=max(pages) if pages else None,
        section=units[0].section,
        n_words=word_count(text),
        strategy=strategy.value,
    )


# --- Strategy 1: fixed-size ------------------------------------------------------


def fixed_size_chunks(blocks: list[Block], chunk_size: int = 200, overlap: int = 0) -> list[Chunk]:
    """Sliding window of words. Ignores sentences and sections (the naive baseline)."""
    _check_sizes(chunk_size, overlap)
    words = [_Unit(w, b.page, b.section, 1) for b in blocks for w in b.text.split()]
    step = chunk_size - overlap
    chunks: list[Chunk] = []
    for start in range(0, len(words), step):
        chunks.append(_make_chunk(len(chunks), words[start : start + chunk_size], ChunkStrategy.FIXED))
        if start + chunk_size >= len(words):
            break
    return chunks


# --- Strategy 2: sentence-aware ----------------------------------------------------


def sentence_chunks(
    blocks: list[Block], chunk_size: int = 200, overlap: int = 40, length_fn: LengthFn = word_count
) -> list[Chunk]:
    """Fill chunks with whole sentences, starting a new one at each new section.

    A page break also starts a new chunk once the current one is half full, so most
    citations point to one page. Overlap is whole sentences, never across a break.
    """
    _check_sizes(chunk_size, overlap)
    groups: list[list[_Unit]] = []
    current: list[_Unit] = []
    size = 0

    for unit in _sentence_units(blocks, chunk_size, length_fn):
        section_changed = bool(current) and unit.section != current[-1].section
        page_break = bool(current) and unit.page != current[-1].page and size >= chunk_size // 2
        if current and (size + unit.size > chunk_size or section_changed or page_break):
            groups.append(current)
            carry: list[_Unit] = []
            carried = 0
            if not (section_changed or page_break):
                for prev in reversed(current):
                    if carried + prev.size > overlap:
                        break
                    carry.insert(0, prev)
                    carried += prev.size
            if carried + unit.size > chunk_size:
                carry, carried = [], 0
            current, size = carry, carried
        current.append(unit)
        size += unit.size

    if current:
        groups.append(current)
    return [_make_chunk(i, g, ChunkStrategy.SENTENCE) for i, g in enumerate(groups)]


# --- Strategy 3: semantic ----------------------------------------------------------


def semantic_chunks(
    blocks: list[Block],
    embed_fn: EmbedFn,
    max_size: int = 200,
    min_size: int = 50,
    breakpoint_percentile: float = 90.0,
    buffer: int = 1,
    length_fn: LengthFn = word_count,
) -> list[Chunk]:
    """Start a new chunk where the topic changes between sentences.

    distance_i = 1 - cos(e_i, e_{i+1}); split where it's above the percentile threshold.
    """
    if max_size <= 0 or not 0 <= min_size <= max_size:
        raise ValueError("require 0 <= min_size <= max_size and max_size > 0")
    units = _sentence_units(blocks, max_size, length_fn)
    if not units:
        return []

    distances = np.zeros(0)
    if len(units) > 1:
        # Embed each sentence with its neighbours, so very short ones don't throw it off.
        windows = [
            " ".join(u.text for u in units[max(0, i - buffer) : i + buffer + 1]) for i in range(len(units))
        ]
        emb = np.asarray(embed_fn(windows), dtype=float)
        emb = emb / np.clip(np.linalg.norm(emb, axis=1, keepdims=True), 1e-12, None)
        distances = 1.0 - np.sum(emb[:-1] * emb[1:], axis=1)
    threshold = float(np.percentile(distances, breakpoint_percentile)) if distances.size else 0.0

    groups: list[list[_Unit]] = [[units[0]]]
    size = units[0].size
    for i in range(1, len(units)):
        unit = units[i]
        boundary = (
            distances[i - 1] > threshold
            or unit.section != units[i - 1].section
            or size + unit.size > max_size
        )
        if boundary:
            groups.append([unit])
            size = unit.size
        else:
            groups[-1].append(unit)
            size += unit.size

    # Merge groups that are too small into the previous one, if it fits and the section matches.
    merged: list[list[_Unit]] = []
    for group in groups:
        group_size = sum(u.size for u in group)
        if (
            merged
            and group_size < min_size
            and merged[-1][-1].section == group[0].section
            and sum(u.size for u in merged[-1]) + group_size <= max_size
        ):
            merged[-1].extend(group)
        else:
            merged.append(group)
    return [_make_chunk(i, g, ChunkStrategy.SEMANTIC) for i, g in enumerate(merged)]


# --- Dispatcher ----------------------------------------------------------------------


def chunk_document(
    doc: ParsedDocument,
    strategy: ChunkStrategy | str = ChunkStrategy.SENTENCE,
    chunk_size: int = 200,
    overlap: int = 40,
    *,
    embed_fn: EmbedFn | None = None,
    length_fn: LengthFn = word_count,
    semantic_min_size: int = 50,
    semantic_percentile: float = 90.0,
    semantic_buffer: int = 1,
) -> list[Chunk]:
    strategy = ChunkStrategy(strategy)
    if strategy is ChunkStrategy.FIXED:
        return fixed_size_chunks(doc.blocks, chunk_size, overlap)
    if strategy is ChunkStrategy.SENTENCE:
        return sentence_chunks(doc.blocks, chunk_size, overlap, length_fn)
    if embed_fn is None:
        raise ValueError("semantic chunking requires an embed_fn")
    return semantic_chunks(
        doc.blocks, embed_fn, chunk_size, min(semantic_min_size, chunk_size),
        semantic_percentile, semantic_buffer, length_fn,
    )
