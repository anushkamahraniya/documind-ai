import pytest

from app.ingestion.parser import ParseError, parse_document, parse_markdown
from app.ingestion.preprocessing import (
    clean_document,
    normalize_text,
    remove_repeating_edge_lines,
    unwrap_lines,
)
from app.ingestion.schemas import FileType

# --- parsing ------------------------------------------------------------------


def test_pdf_blocks_keep_page_numbers(make_pdf):
    parsed = parse_document(make_pdf(["alpha text", "beta text"]), FileType.PDF)
    assert parsed.num_pages == 2
    assert [b.page for b in parsed.blocks] == [1, 2]
    assert "beta" in parsed.blocks[1].text


def test_pdf_without_text_fails_with_clear_message(make_pdf):
    with pytest.raises(ParseError, match="scanned"):
        parse_document(make_pdf(["", ""]), FileType.PDF)


def test_corrupt_pdf_raises_parse_error():
    with pytest.raises(ParseError, match="corrupt"):
        parse_document(b"%PDF-1.7 garbage that is not a pdf", FileType.PDF)


def test_docx_tracks_sections_and_extracts_tables(make_docx):
    def build(doc):
        doc.add_paragraph("Preamble before any heading.")
        doc.add_heading("Leave", level=1)
        doc.add_paragraph("Employees get 18 days.")
        table = doc.add_table(rows=2, cols=2)
        table.rows[0].cells[0].text, table.rows[0].cells[1].text = "Tool", "Use"
        table.rows[1].cells[0].text, table.rows[1].cells[1].text = "Qdrant", "Vectors"
        doc.add_heading("Security", level=1)
        doc.add_paragraph("Encrypt laptops.")

    parsed = parse_document(make_docx(build), FileType.DOCX)
    by_text = {b.text: b.section for b in parsed.blocks}
    assert by_text["Preamble before any heading."] is None
    assert by_text["Employees get 18 days."] == "Leave"
    assert by_text["Tool | Use\nQdrant | Vectors"] == "Leave"
    assert by_text["Encrypt laptops."] == "Security"
    assert all(b.page is None for b in parsed.blocks)


def test_markdown_sections_strip_syntax_and_ignore_headings_in_code():
    md = (
        "Intro line\n"
        "# Dense\n"
        "Uses a **bi-encoder** like [BGE](https://x.y).\n"
        "```\n# not a heading\n```\n"
        "## Sparse\n"
        "BM25 uses `terms`.\n"
    ).encode()
    blocks = parse_markdown(md).blocks
    assert [b.section for b in blocks] == [None, "Dense", "Sparse"]
    assert "Uses a bi-encoder like BGE." in blocks[1].text
    assert "# not a heading" in blocks[1].text  # code kept as content, not a section
    assert "BM25 uses terms." in blocks[2].text


def test_empty_text_file_raises():
    with pytest.raises(ParseError):
        parse_document(b"   \n  ", FileType.TXT)


# --- cleaning -------------------------------------------------------------------


def test_normalize_text_fixes_ligatures_hyphenation_and_whitespace():
    raw = "The ﬁle uses embed-\nding models.\x07\n\n\n\nNext   para"
    assert normalize_text(raw) == "The file uses embedding models.\n\nNext para"


def test_normalize_keeps_hyphen_before_capitalised_word():
    assert normalize_text("Covid-\n19 and Anglo-\nSaxon") == "Covid-\n19 and Anglo-\nSaxon"


def test_repeating_headers_and_page_numbers_are_removed_only_at_edges():
    names = ["alpha", "beta", "gamma", "delta"]
    pages = [
        f"ACME Manual\nIntro to {n}.\n{n} details.\nACME Manual\nClosing {n} remark.\nPage {i} of 4"
        for i, n in enumerate(names, start=1)
    ]
    cleaned = remove_repeating_edge_lines(pages)
    for n, page in zip(names, cleaned):
        # Header (top edge) and footer (bottom edge) removed; the same text mid-page is kept.
        assert page == f"Intro to {n}.\n{n} details.\nACME Manual\nClosing {n} remark."


def test_single_page_documents_are_left_alone():
    pages = ["Header\nbody one"]
    assert remove_repeating_edge_lines(pages) == pages


def test_two_page_documents_lose_shared_header():
    assert remove_repeating_edge_lines(["Header\nbody one", "Header\nbody two"]) == ["body one", "body two"]


def test_unwrap_lines_joins_wrapped_lines_but_keeps_paragraphs():
    assert unwrap_lines("one\ntwo\n\nthree\nfour") == "one two\n\nthree four"


def test_clean_document_on_real_pdf_removes_header_and_footer(make_pdf):
    data = make_pdf(["First body.", "Second body.", "Third body."], header="Company Confidential", footer=True)
    cleaned = clean_document(parse_document(data, FileType.PDF))
    assert [b.text for b in cleaned.blocks] == ["First body.", "Second body.", "Third body."]
    assert [b.page for b in cleaned.blocks] == [1, 2, 3]
