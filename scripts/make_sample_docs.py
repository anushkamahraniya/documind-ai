"""Create one sample file per supported format in data/samples/.

The PDF has a repeated header, a "Page N of M" footer and a word split across
a line, so the cleaning steps have something to fix.

Usage: python scripts/make_sample_docs.py
"""

from pathlib import Path

import pymupdf
from docx import Document

OUT = Path("data/samples")

PDF_PAGES = [
    "Leave Policy\n\nFull-time employees accrue 1.5 days of paid annual leave per month, up to "
    "18 days per calendar year. Unused leave of up to 5 days may be carried over. Leave requests "
    "must be submitted through the HR portal at least two weeks in advance for absences longer "
    "than three days.",
    "Remote Work\n\nEmployees may work remotely up to three days per week. Remote work requests "
    "must be approved by the team lead at least 5 working days in advance. The company provides a "
    "one-time home-office allowance of 300 EUR for ergo-\nnomic equipment.",
    "Equipment and Security\n\nLaptops must be returned to the IT department within 7 days of an "
    "employee's last working day. All laptops use full-disk encryption. Lost devices must be "
    "reported to security within 24 hours.",
    "Expenses\n\nTravel expenses are reimbursed within 30 days of submission. Receipts are "
    "required for every expense above 25 EUR. Economy class is the default for flights shorter "
    "than six hours.",
]


def make_pdf(path: Path) -> None:
    doc = pymupdf.open()
    total = len(PDF_PAGES)
    for number, body in enumerate(PDF_PAGES, start=1):
        page = doc.new_page()
        page.insert_text((72, 50), "Orion Analytics - Internal Policy Manual (fictional)", fontsize=9)
        page.insert_textbox(pymupdf.Rect(72, 90, 523, 760), body, fontsize=12)
        page.insert_text((270, 810), f"Page {number} of {total}", fontsize=9)
    doc.set_metadata({"title": "Orion Analytics Policy Manual"})
    doc.save(path)
    doc.close()


def make_docx(path: Path) -> None:
    doc = Document()
    doc.core_properties.title = "Team Onboarding Guide"
    doc.add_heading("Team Onboarding Guide", level=0)
    doc.add_heading("First Week", level=1)
    doc.add_paragraph(
        "New engineers receive repository access on their first day. Dr. Rivera runs the "
        "architecture walkthrough on Wednesday. Each new hire is paired with a buddy for 30 days."
    )
    doc.add_heading("Tooling", level=1)
    doc.add_paragraph("The team uses the following services.")
    table = doc.add_table(rows=3, cols=2)
    for row, (tool, purpose) in zip(table.rows, [("Tool", "Purpose"), ("Qdrant", "Vector search"),
                                                 ("MLflow", "Experiment tracking")]):
        row.cells[0].text, row.cells[1].text = tool, purpose
    doc.add_heading("On-call", level=1)
    doc.add_paragraph("Engineers join the on-call rotation after three months. Rotations last one week.")
    doc.save(path)


MARKDOWN = """# Retrieval Notes

## Dense retrieval
Dense retrieval encodes queries and passages with a **bi-encoder** such as
[BGE](https://huggingface.co/BAAI/bge-base-en-v1.5). Similar meanings map to nearby vectors.

## Sparse retrieval
BM25 scores documents by matching *terms*. It is strong for identifiers like `ERR-4012`.

```python
# This heading-like line is code, not a section:
# Not a heading
score = bm25.score(query)
```

## Reranking
A cross-encoder reads the query and passage together and is more accurate but slower.
"""

TEXT = (
    "Meeting notes, 12 March.\n\n"
    "The team agreed to evaluate three chunking strategies. Fixed-size chunking is the baseline. "
    "Semantic chunking will be tested with a 90th percentile breakpoint.\n"
    "Action items: prepare the evaluation dataset by Friday."
)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    make_pdf(OUT / "policy_manual.pdf")
    make_docx(OUT / "onboarding_guide.docx")
    (OUT / "retrieval_notes.md").write_text(MARKDOWN, encoding="utf-8")
    (OUT / "meeting_notes.txt").write_text(TEXT, encoding="utf-8")
    for p in sorted(OUT.iterdir()):
        print(f"Wrote {p}")


if __name__ == "__main__":
    main()
