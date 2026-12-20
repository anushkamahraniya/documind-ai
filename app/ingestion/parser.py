"""Pull the text out of each file type into a common list of Blocks."""

from __future__ import annotations

import io
import re

from app.ingestion.schemas import Block, FileType, ParsedDocument
from app.ingestion.validation import decode_text


class ParseError(Exception):
    """The file looked valid, but its text couldn't be extracted."""


def parse_document(data: bytes, file_type: FileType) -> ParsedDocument:
    parsers = {
        FileType.PDF: parse_pdf,
        FileType.DOCX: parse_docx,
        FileType.TXT: parse_txt,
        FileType.MD: parse_markdown,
    }
    return parsers[file_type](data)


# --- PDF -----------------------------------------------------------------------


def parse_pdf(data: bytes) -> ParsedDocument:
    try:
        import pymupdf
    except ImportError:
        # Some Windows security policies block PyMuPDF's DLL;
        # pypdf is pure Python, so it always works.
        return _parse_pdf_pypdf(data)

    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:  # PyMuPDF raises several exception types for corrupt files
        raise ParseError("The PDF is corrupt or unreadable.") from exc

    with doc:
        if doc.needs_pass:
            raise ParseError("The PDF is password-protected.")
        if doc.page_count == 0:  # PyMuPDF may "repair" garbage into an empty document
            raise ParseError("The PDF is corrupt or has no pages.")
        title = (doc.metadata or {}).get("title") or None
        blocks = [Block(page.get_text("text"), page=i) for i, page in enumerate(doc, start=1)]
        num_pages = doc.page_count

    if not any(b.text.strip() for b in blocks):
        raise ParseError("No extractable text. The PDF may contain scanned images (OCR is not supported yet).")
    return ParsedDocument(FileType.PDF, blocks, title=title, num_pages=num_pages)


def _parse_pdf_pypdf(data: bytes) -> ParsedDocument:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise ParseError("The PDF is password-protected.")
        pages = list(reader.pages)
    except ParseError:
        raise
    except (PdfReadError, ValueError, KeyError, TypeError, OSError) as exc:
        raise ParseError("The PDF is corrupt or unreadable.") from exc
    if not pages:
        raise ParseError("The PDF is corrupt or has no pages.")

    blocks = []
    for i, page in enumerate(pages, start=1):
        try:
            text = page.extract_text() or ""
        except Exception:  # one damaged page should not sink the whole document
            text = ""
        blocks.append(Block(text, page=i))
    if not any(b.text.strip() for b in blocks):
        raise ParseError("No extractable text. The PDF may contain scanned images (OCR is not supported yet).")
    title = (reader.metadata or {}).get("/Title") or None
    return ParsedDocument(FileType.PDF, blocks, title=str(title) if title else None, num_pages=len(pages))


# --- DOCX ----------------------------------------------------------------------


def _is_heading(style_name: str) -> bool:
    name = style_name.lower()
    return name.startswith("heading") or name == "title"


def parse_docx(data: bytes) -> ParsedDocument:
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    try:
        doc = Document(io.BytesIO(data))
    except Exception as exc:
        raise ParseError("The DOCX file is corrupt or unreadable.") from exc

    blocks: list[Block] = []
    section: str | None = None
    # iter_inner_content yields paragraphs and tables in document order.
    for item in doc.iter_inner_content():
        if isinstance(item, Paragraph):
            text = item.text.strip()
            if not text:
                continue
            style = item.style.name if item.style is not None else ""
            if _is_heading(style or ""):
                section = text
            blocks.append(Block(text, page=None, section=section))
        elif isinstance(item, Table):
            rows = []
            for row in item.rows:
                cells: list[str] = []
                for cell in row.cells:
                    value = cell.text.strip()
                    if not cells or value != cells[-1]:  # merged cells repeat their text
                        cells.append(value)
                rows.append(" | ".join(cells))
            table_text = "\n".join(r for r in rows if r.strip(" |"))
            if table_text:
                blocks.append(Block(table_text, page=None, section=section))

    if not blocks:
        raise ParseError("The document contains no text.")
    title = doc.core_properties.title or None
    return ParsedDocument(FileType.DOCX, blocks, title=title)


# --- TXT / Markdown --------------------------------------------------------------


def parse_txt(data: bytes) -> ParsedDocument:
    text = decode_text(data)
    if not text.strip():
        raise ParseError("The document contains no text.")
    return ParsedDocument(FileType.TXT, [Block(text)])


_MD_HEADING = re.compile(r"^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$")
_MD_FENCE = re.compile(r"^\s{0,3}(```|~~~)")
_MD_IMAGE = re.compile(r"!\[([^\]]*)\]\([^)]*\)")
_MD_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_MD_EMPHASIS = re.compile(r"(\*\*|__|\*|`)")


def _strip_inline_markdown(line: str) -> str:
    line = _MD_IMAGE.sub(r"\1", line)
    line = _MD_LINK.sub(r"\1", line)
    return _MD_EMPHASIS.sub("", line)


def parse_markdown(data: bytes) -> ParsedDocument:
    text = decode_text(data)
    blocks: list[Block] = []
    section: str | None = None
    buffer: list[str] = []
    in_code = False

    def flush() -> None:
        content = "\n".join(buffer).strip()
        if content:
            blocks.append(Block(content, page=None, section=section))
        buffer.clear()

    for line in text.splitlines():
        if _MD_FENCE.match(line):
            in_code = not in_code
            continue  # drop the fence markers, keep the code itself
        heading = None if in_code else _MD_HEADING.match(line)
        if heading:
            flush()
            section = _strip_inline_markdown(heading.group(2))
            buffer.append(section)  # keep the heading text searchable
        else:
            buffer.append(line if in_code else _strip_inline_markdown(line))
    flush()

    if not blocks:
        raise ParseError("The document contains no text.")
    return ParsedDocument(FileType.MD, blocks)
