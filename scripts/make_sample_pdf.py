"""Create a small 3-page PDF with known facts, for demos and smoke tests.

Usage: python scripts/make_sample_pdf.py [output_path]
"""

import sys
from pathlib import Path

import pymupdf

PAGES = [
    (
        "Text Embeddings\n\n"
        "A text embedding is a dense vector that represents the meaning of a piece of text. "
        "The model BAAI/bge-base-en-v1.5 produces 768-dimensional embeddings. "
        "Embeddings are trained with a contrastive objective that pulls a query towards its "
        "relevant passage and pushes it away from irrelevant passages. When embeddings are "
        "normalised to unit length, cosine similarity is equal to the dot product."
    ),
    (
        "Keyword Retrieval with BM25\n\n"
        "BM25 ranks documents by the query terms they contain. Rare terms receive a higher "
        "inverse document frequency weight than common terms. The parameter k1 controls "
        "term-frequency saturation, so the tenth occurrence of a word adds much less than the "
        "first. The parameter b controls document length normalisation; a typical value is 0.75. "
        "BM25 is strong for exact identifiers such as error codes, but it cannot match synonyms."
    ),
    (
        "Orion Analytics Employee Handbook (fictional)\n\n"
        "Full-time employees accrue 1.5 days of paid annual leave per month, up to a maximum "
        "of 18 days per calendar year. Unused leave of up to 5 days may be carried over to the "
        "next year. Remote work requests must be approved by the team lead at least 5 working "
        "days in advance. Laptops must be returned to the IT department within 7 days of an "
        "employee's last working day."
    ),
]


def main(out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    doc = pymupdf.open()
    for text in PAGES:
        page = doc.new_page()  # A4 by default
        page.insert_textbox(pymupdf.Rect(72, 72, 523, 770), text, fontsize=12)
    doc.save(out)
    doc.close()
    print(f"Wrote {out} ({len(PAGES)} pages)")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data/raw/sample_handbook.pdf"))
