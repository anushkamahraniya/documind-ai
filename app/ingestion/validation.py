"""Upload checks: file name, extension, MIME type, file contents and size.

All checks run on the server, and every error message is safe to show users.
"""

from __future__ import annotations

import io
import re
import unicodedata
import zipfile
from pathlib import Path

from app.ingestion.schemas import FileType


class FileValidationError(ValueError):
    """The upload was rejected. The message can be shown to the user."""

    status_code = 400


class UnsupportedFileTypeError(FileValidationError):
    status_code = 415


class FileTooLargeError(FileValidationError):
    status_code = 413


EXTENSION_TYPES: dict[str, FileType] = {
    ".pdf": FileType.PDF,
    ".docx": FileType.DOCX,
    ".txt": FileType.TXT,
    ".md": FileType.MD,
    ".markdown": FileType.MD,
}

ALLOWED_MIME: dict[FileType, set[str]] = {
    FileType.PDF: {"application/pdf"},
    FileType.DOCX: {"application/vnd.openxmlformats-officedocument.wordprocessingml.document"},
    FileType.TXT: {"text/plain"},
    FileType.MD: {"text/markdown", "text/x-markdown", "text/plain"},
}
# Clients send these when they don't know the type. We still check the contents.
GENERIC_MIME = {"", "application/octet-stream", "binary/octet-stream"}

_UTF16_BOMS = (b"\xff\xfe", b"\xfe\xff")
_OWNER_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def safe_filename(name: str) -> str:
    """Strip directories and unsafe characters: '../../x/report v2.PDF' -> 'report v2.pdf'."""
    name = unicodedata.normalize("NFKC", name).replace("\\", "/").split("/")[-1]
    stem, dot, ext = name.rpartition(".")
    if not dot:
        stem, ext = name, ""
    stem = re.sub(r"[^\w\- ]", "_", stem).strip(" ._")
    ext = re.sub(r"[^\w]", "", ext).lower()
    if not stem:
        raise FileValidationError("Invalid file name.")
    return f"{stem[:150]}.{ext}" if ext else stem[:150]


def validate_owner_id(owner_id: str) -> str:
    if not _OWNER_ID.fullmatch(owner_id):
        raise FileValidationError("Invalid owner id.")
    return owner_id


def decode_text(data: bytes) -> str:
    """Decode a text upload strictly: UTF-8 (optional BOM) or UTF-16 with BOM."""
    try:
        text = data.decode("utf-16") if data.startswith(_UTF16_BOMS) else data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise FileValidationError("Text files must be UTF-8 encoded.") from exc
    if "\x00" in text:
        raise FileValidationError("The file looks binary, not text.")
    return text


def _check_docx(data: bytes, max_uncompressed_bytes: int) -> None:
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise FileValidationError("File content is not a valid DOCX document.") from exc
    with archive:
        names = set(archive.namelist())
        if "word/document.xml" not in names or "[Content_Types].xml" not in names:
            raise FileValidationError("File content is not a valid DOCX document.")
        if any(n.lower().endswith("vbaproject.bin") for n in names):
            raise FileValidationError("Macro-enabled documents are not accepted.")
        uncompressed = sum(info.file_size for info in archive.infolist())
        if uncompressed > max_uncompressed_bytes:
            raise FileValidationError("Document expands to an unsafe size when decompressed.")


def validate_upload(
    filename: str,
    data: bytes,
    max_bytes: int,
    declared_mime: str | None = None,
    max_uncompressed_bytes: int = 200 * 1024 * 1024,
) -> FileType:
    """Return the detected FileType or raise FileValidationError."""
    file_type = EXTENSION_TYPES.get(Path(filename).suffix.lower())
    if file_type is None:
        allowed = ", ".join(sorted(EXTENSION_TYPES))
        raise UnsupportedFileTypeError(f"Unsupported file type. Allowed: {allowed}.")

    if not data:
        raise FileValidationError("The file is empty.")
    if len(data) > max_bytes:
        raise FileTooLargeError(f"The file exceeds the {max_bytes / 1024 / 1024:.0f} MB limit.")

    if declared_mime is not None:
        mime = declared_mime.split(";")[0].strip().lower()
        if mime not in GENERIC_MIME and mime not in ALLOWED_MIME[file_type]:
            raise UnsupportedFileTypeError(f"Declared content type '{mime}' does not match the extension.")

    # Trust the contents, not the name: a renamed file must not get through.
    if file_type is FileType.PDF:
        if b"%PDF-" not in data[:1024]:
            raise FileValidationError("File content is not a PDF.")
    elif file_type is FileType.DOCX:
        _check_docx(data, max_uncompressed_bytes)
    else:
        decode_text(data)

    return file_type
