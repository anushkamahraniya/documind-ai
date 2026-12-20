"""Fixtures that build small documents in memory (no files from disk, no models)."""

import io

import pytest


@pytest.fixture(autouse=True)
def _reset_rate_limits():
    """Reset the login rate limiters before each test."""
    from app.api import auth

    for limiter in (auth._login_limiter, auth._demo_limiter):
        limiter._hits.clear()
    yield


def _pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _text_op(x: float, y: float, size: int, text: str) -> str:
    # PDF y counts from the bottom (A4 is 842 pt tall); callers count from the top.
    return f"BT /F1 {size} Tf {x} {842 - y} Td ({_pdf_escape(text)}) Tj ET"


def build_pdf(pages: list[str], header: str | None = None, footer: bool = False) -> bytes:
    """A tiny valid PDF with real text, written by hand.

    No PDF library needed (PyMuPDF can be blocked on Windows), and both PyMuPDF
    and pypdf can read it.
    """
    objects: list[bytes] = []

    def add(body: str | bytes) -> int:
        objects.append(body.encode("latin-1") if isinstance(body, str) else body)
        return len(objects)

    font = add("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    pages_id = len(objects) + 1 + 2 * len(pages)  # reserved after the page objects
    page_ids = []
    for i, body in enumerate(pages, start=1):
        ops = []
        if header:
            ops.append(_text_op(72, 50, 9, header))
        for n, line in enumerate(body.splitlines()):
            ops.append(_text_op(72, 100 + 14 * n, 11, line))
        if footer:
            ops.append(_text_op(270, 810, 9, f"Page {i} of {len(pages)}"))
        stream = "\n".join(ops).encode("latin-1")
        content = add(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
        page_ids.append(add(f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 595 842] "
                            f"/Resources << /Font << /F1 {font} 0 R >> >> /Contents {content} 0 R >>"))
    assert add(f"<< /Type /Pages /Kids [{' '.join(f'{p} 0 R' for p in page_ids)}] /Count {len(pages)} >>") == pages_id
    catalog = add(f"<< /Type /Catalog /Pages {pages_id} 0 R >>")

    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for n, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % n + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, catalog, xref)
    return bytes(out)


@pytest.fixture
def make_pdf():
    return build_pdf


@pytest.fixture
def make_docx():
    from docx import Document

    def _make(build) -> bytes:
        doc = Document()
        build(doc)
        buf = io.BytesIO()
        doc.save(buf)
        return buf.getvalue()

    return _make
