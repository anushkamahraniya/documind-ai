"""Build the sample documents used by demo mode (demo_data/).

All organisations, people and figures in these documents are fictional.

Usage: python scripts/build_demo_data.py
"""

from __future__ import annotations

import json
from pathlib import Path

import pymupdf
from docx import Document

OUT = Path("demo_data")
ORG = "Orion Analytics (fictional company)"


def pdf(path: Path, title: str, pages: list[str]) -> None:
    doc = pymupdf.open()
    for number, body in enumerate(pages, start=1):
        page = doc.new_page()
        page.insert_text((72, 48), f"{ORG} - {title}", fontsize=8.5, color=(0.4, 0.4, 0.45))
        page.insert_textbox(pymupdf.Rect(72, 80, 523, 770), body, fontsize=11, lineheight=1.35)
        page.insert_text((265, 812), f"Page {number} of {len(pages)}", fontsize=8.5, color=(0.4, 0.4, 0.45))
    doc.set_metadata({"title": title, "author": ORG})
    doc.save(path)
    doc.close()


HANDBOOK = [
    "Employee Handbook 2025\n\n"
    "1. Paid Leave\n"
    "Full-time employees accrue 1.5 days of paid annual leave per month, up to 18 days per calendar "
    "year. Part-time employees accrue leave pro rata. Unused leave of up to 5 days may be carried over "
    "into the next year; any remaining days expire on 31 March. Leave requests longer than three "
    "consecutive days must be submitted through the HR portal at least two weeks in advance.\n\n"
    "2. Sick Leave\n"
    "Employees receive 10 days of paid sick leave per year. A medical certificate is required for "
    "absences longer than three consecutive working days.",
    "3. Remote Work\n"
    "Employees may work remotely up to three days per week. Remote work requests must be approved by "
    "the team lead at least 5 working days in advance. Fully remote arrangements require approval "
    "from both the department head and HR, and are reviewed every six months.\n\n"
    "4. Home-Office Allowance\n"
    "The company provides a one-time home-office allowance of 300 EUR for ergonomic equipment such as "
    "chairs, monitors and keyboards. Receipts must be submitted within 60 days of purchase.",
    "5. Equipment and Security\n"
    "Laptops must be returned to the IT department within 7 days of an employee's last working day. "
    "All laptops use full-disk encryption and must lock automatically after 5 minutes of inactivity. "
    "Lost or stolen devices must be reported to the security team within 24 hours. Customer data "
    "must never be stored on personal devices.\n\n"
    "6. Expenses\n"
    "Travel expenses are reimbursed within 30 days of submission. Receipts are required for every "
    "expense above 25 EUR. Economy class is the default for flights shorter than six hours; business "
    "class requires director approval.",
]

BUSINESS_REVIEW = [
    "Q3 2025 Business Review\n\n"
    "Executive Summary\n"
    "Revenue for the third quarter reached 4.8 million EUR, an increase of 18% compared with Q3 2024 "
    "and 6% compared with Q2 2025. Growth was driven mainly by the new Enterprise Search product, "
    "which contributed 1.1 million EUR in its first full quarter, and by expansion within existing "
    "customer accounts. Gross margin improved from 71% to 74% because cloud hosting costs per "
    "customer fell after the migration to a new infrastructure provider.\n\n"
    "Customers\n"
    "The company ended the quarter with 312 paying customers, up from 287 in Q2. Net revenue "
    "retention was 112%. Monthly churn decreased from 1.9% to 1.4%, which the customer success team "
    "attributes to the new onboarding programme introduced in July.",
    "Costs and Headcount\n"
    "Operating expenses were 3.9 million EUR. Headcount grew from 64 to 71 employees, with most new "
    "hires in engineering and customer success. Marketing spend was reduced by 10% while lead volume "
    "remained stable.\n\n"
    "Risks\n"
    "The main risks identified for Q4 are a longer sales cycle for enterprise deals, which now "
    "averages 97 days, and dependency on a single cloud provider.\n\n"
    "Outlook\n"
    "For Q4 2025 management expects revenue between 5.1 and 5.3 million EUR. Priorities are launching "
    "the Enterprise Search API, hiring a security lead, and reducing the enterprise sales cycle below "
    "80 days.",
]

RESEARCH_NOTES = """# Research Notes: Retrieval-Augmented Generation

## Why retrieval-augmented generation
Large language models store knowledge in their weights, which are frozen after training. They
cannot know private or recent documents and can produce fluent but unsupported answers.
Retrieval-augmented generation (RAG) retrieves relevant passages at question time and asks the
model to answer only from them, which makes every claim traceable to a source.

## Dense retrieval
A **bi-encoder** such as BGE encodes the query and each passage independently into vectors.
Passages are embedded once at indexing time, so search over millions of passages is fast.
The weakness is that a passage is compressed into one vector before the question is known.

## Sparse retrieval
BM25 ranks passages by matching query terms, weighting rare terms higher and normalising for
passage length. It excels at exact identifiers such as error codes and product names, but it
cannot match synonyms.

## Hybrid retrieval and fusion
Dense and sparse retrieval fail on different queries, so combining them usually improves recall.
Reciprocal Rank Fusion merges ranked lists using only ranks: each passage scores 1/(k + rank) in
every list, with k = 60 as a common default.

## Reranking
A **cross-encoder** reads the query and passage together, so every query token can attend to every
passage token. It is far more accurate than a bi-encoder but too slow for first-stage search, so it
is used to rerank the top 20 to 50 candidates.

## Open questions
- How much does semantic chunking improve over sentence-aware chunking on our data?
- What reranker score threshold best separates answerable from unanswerable questions?
"""

MEETING_NOTES = """Product meeting notes - 14 October 2025

Attendees: product, engineering, customer success.

Decisions
- The Enterprise Search API will launch on 1 December 2025 as a beta for 10 selected customers.
- Pricing for the API will be usage-based: 0.50 EUR per 1,000 queries after a free tier of 50,000 queries per month.
- Single sign-on (SSO) support is moved to Q1 2026 because the security lead position is still open.

Action items
- Engineering: finish rate limiting and audit logging before the beta (owner: platform team, due 20 November).
- Customer success: select the 10 beta customers and schedule onboarding calls (due 7 November).
- Product: write the public API documentation (due 25 November).

Risks raised
- Query latency above 800 ms for large customers; the target for the beta is under 500 ms at the 95th percentile.
"""


def onboarding_docx(path: Path) -> None:
    doc = Document()
    doc.core_properties.title = "Engineering Onboarding Guide"
    doc.add_heading("Engineering Onboarding Guide", level=0)
    doc.add_paragraph(f"{ORG}. This guide explains the first weeks for new engineers.")
    doc.add_heading("First Week", level=1)
    doc.add_paragraph(
        "New engineers receive repository access and a laptop on their first day. Dr. Rivera runs the "
        "architecture walkthrough every Wednesday. Each new hire is paired with an onboarding buddy for "
        "the first 30 days, and the first pull request is expected by the end of week one."
    )
    doc.add_heading("Development Tools", level=1)
    doc.add_paragraph("The engineering team uses the following tools.")
    table = doc.add_table(rows=5, cols=2)
    rows = [("Tool", "Purpose"), ("Qdrant", "Vector search"), ("MLflow", "Experiment tracking"),
            ("GitHub Actions", "Continuous integration"), ("Grafana", "Monitoring and alerting")]
    for row, (tool, purpose) in zip(table.rows, rows):
        row.cells[0].text, row.cells[1].text = tool, purpose
    doc.add_heading("On-call Rotation", level=1)
    doc.add_paragraph(
        "Engineers join the on-call rotation after three months. Rotations last one week, and the "
        "on-call engineer must acknowledge alerts within 15 minutes during business hours and within "
        "30 minutes outside business hours."
    )
    doc.add_heading("Code Review", level=1)
    doc.add_paragraph(
        "Every change requires one approving review. Changes to authentication or billing code require "
        "two approvals, including one from a senior engineer."
    )
    doc.save(path)


MANIFEST = {
    "collections": [
        {"name": "Company Handbook", "description": "HR policies and engineering onboarding"},
        {"name": "Finance", "description": "Quarterly business reviews"},
        {"name": "Research", "description": "Notes on retrieval and RAG"},
        {"name": "Product", "description": "Meeting notes and decisions"},
    ],
    "documents": [
        {"file": "employee_handbook.pdf", "collection": "Company Handbook"},
        {"file": "engineering_onboarding.docx", "collection": "Company Handbook"},
        {"file": "q3_business_review.pdf", "collection": "Finance"},
        {"file": "rag_research_notes.md", "collection": "Research"},
        {"file": "product_meeting_notes.txt", "collection": "Product"},
    ],
    "questions": [
        "How many days of paid leave do employees get per year?",
        "What was the revenue growth in Q3 and what drove it?",
        "How do I request to work remotely?",
        "How does a cross-encoder differ from a bi-encoder?",
        "When does the Enterprise Search API launch and how is it priced?",
        "What is the company's current stock price?",
    ],
}


def main() -> None:
    OUT.mkdir(exist_ok=True)
    pdf(OUT / "employee_handbook.pdf", "Employee Handbook 2025", HANDBOOK)
    pdf(OUT / "q3_business_review.pdf", "Q3 2025 Business Review", BUSINESS_REVIEW)
    onboarding_docx(OUT / "engineering_onboarding.docx")
    (OUT / "rag_research_notes.md").write_text(RESEARCH_NOTES, encoding="utf-8")
    (OUT / "product_meeting_notes.txt").write_text(MEETING_NOTES, encoding="utf-8")
    (OUT / "manifest.json").write_text(json.dumps(MANIFEST, indent=2), encoding="utf-8")
    for p in sorted(OUT.iterdir()):
        print(f"{p}  ({p.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
