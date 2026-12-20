"""Data structures shared by the ingestion stages."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel


class FileType(StrEnum):
    PDF = "pdf"
    DOCX = "docx"
    TXT = "txt"
    MD = "md"


class IngestionStatus(StrEnum):
    PENDING = "pending"
    PARSING = "parsing"
    CHUNKING = "chunking"
    CHUNKED = "chunked"  # the CLI stops here; the web app goes on to embed and index
    FAILED = "failed"


class ChunkStrategy(StrEnum):
    FIXED = "fixed"
    SENTENCE = "sentence"
    SEMANTIC = "semantic"


@dataclass
class Block:
    """A piece of extracted text and where it came from."""

    text: str
    page: int | None = None  # 1-based page for PDF; None for formats without pages
    section: str | None = None  # nearest heading, when the format has headings


@dataclass
class ParsedDocument:
    file_type: FileType
    blocks: list[Block]
    title: str | None = None
    num_pages: int | None = None


@dataclass
class Chunk:
    chunk_index: int
    text: str
    page_start: int | None
    page_end: int | None
    section: str | None
    n_words: int
    strategy: str


class DocumentRecord(BaseModel):
    """Registry entry: one per (owner, document). Persisted as JSON."""

    doc_id: str
    owner_id: str
    filename: str
    file_type: FileType
    content_hash: str
    size_bytes: int
    version: int = 1
    status: IngestionStatus = IngestionStatus.PENDING
    error: str | None = None
    title: str | None = None
    num_pages: int | None = None
    num_chunks: int = 0
    chunk_strategy: ChunkStrategy | None = None
    created_at: datetime
    updated_at: datetime
