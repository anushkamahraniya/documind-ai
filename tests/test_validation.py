import io
import zipfile

import pytest

from app.ingestion.schemas import FileType
from app.ingestion.validation import (
    FileValidationError,
    decode_text,
    safe_filename,
    validate_owner_id,
    validate_upload,
)

MB = 1024 * 1024


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("report.PDF", "report.pdf"),
        ("../../etc/passwd.pdf", "passwd.pdf"),
        ("..\\..\\windows\\x.docx", "x.docx"),
        ("my notes (v2).md", "my notes _v2.md"),  # unsafe chars -> "_", trailing "_" trimmed
    ],
)
def test_safe_filename_strips_paths_and_unsafe_characters(raw, expected):
    assert safe_filename(raw) == expected


def test_safe_filename_rejects_empty_names():
    with pytest.raises(FileValidationError):
        safe_filename("../.pdf")


@pytest.mark.parametrize("owner", ["../admin", "a/b", "", "x" * 65])
def test_owner_id_must_be_a_safe_path_component(owner):
    with pytest.raises(FileValidationError):
        validate_owner_id(owner)


def test_valid_files_are_detected(make_pdf, make_docx):
    pdf = make_pdf(["hello"])
    docx = make_docx(lambda d: d.add_paragraph("hello"))
    assert validate_upload("a.pdf", pdf, MB) is FileType.PDF
    assert validate_upload("a.docx", docx, MB) is FileType.DOCX
    assert validate_upload("a.txt", b"hello", MB) is FileType.TXT
    assert validate_upload("a.markdown", b"# hi", MB) is FileType.MD


def test_unsupported_extension_is_rejected():
    with pytest.raises(FileValidationError, match="Unsupported"):
        validate_upload("tool.exe", b"MZ...", MB)


def test_empty_and_oversized_files_are_rejected():
    with pytest.raises(FileValidationError, match="empty"):
        validate_upload("a.txt", b"", MB)
    with pytest.raises(FileValidationError, match="limit"):
        validate_upload("a.txt", b"x" * (MB + 1), MB)


def test_renamed_binary_is_rejected_by_content_sniffing():
    with pytest.raises(FileValidationError, match="not a PDF"):
        validate_upload("invoice.pdf", b"MZ\x90\x00 executable bytes", MB)
    with pytest.raises(FileValidationError, match="not a valid DOCX"):
        validate_upload("letter.docx", b"plain text pretending", MB)


def test_mismatched_declared_mime_is_rejected_but_generic_is_allowed(make_pdf):
    pdf = make_pdf(["hello"])
    with pytest.raises(FileValidationError, match="does not match"):
        validate_upload("a.pdf", pdf, MB, declared_mime="image/png")
    assert validate_upload("a.pdf", pdf, MB, declared_mime="application/octet-stream") is FileType.PDF
    assert validate_upload("a.pdf", pdf, MB, declared_mime="application/pdf; charset=binary") is FileType.PDF


def _zip(entries: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, content in entries.items():
            z.writestr(name, content)
    return buf.getvalue()


def test_zip_bomb_docx_is_rejected():
    bomb = _zip({"[Content_Types].xml": b"<x/>", "word/document.xml": b"0" * (5 * MB)})
    assert len(bomb) < 100_000  # tiny on disk...
    with pytest.raises(FileValidationError, match="unsafe size"):
        validate_upload("bomb.docx", bomb, MB, max_uncompressed_bytes=MB)  # ...huge when expanded


def test_macro_enabled_docx_is_rejected():
    docm = _zip({"[Content_Types].xml": b"<x/>", "word/document.xml": b"<x/>", "word/vbaProject.bin": b"x"})
    with pytest.raises(FileValidationError, match="Macro"):
        validate_upload("macro.docx", docm, MB)


def test_text_must_be_utf8_and_not_binary():
    assert decode_text("café".encode("utf-8-sig")) == "café"
    assert decode_text("café".encode("utf-16")) == "café"
    with pytest.raises(FileValidationError, match="UTF-8"):
        decode_text("café".encode("latin-1"))
    with pytest.raises(FileValidationError, match="binary"):
        decode_text(b"abc\x00def")
