---
title: DocuMind AI
emoji: 📄
colorFrom: gray
colorTo: gray
sdk: gradio
python_version: "3.12"
app_file: space_app.py
pinned: false
license: mit
short_description: Ask questions about your documents, with cited answers
---

# DocuMind AI

Upload PDFs, Word, text or Markdown files and ask questions in plain language.
Every answer links to the exact page and passage it came from, and when the
documents don't contain the answer, it says so.

Click **Try Live Demo** to open a private workspace with sample documents.
It's deleted after 24 hours.

**How this demo runs:** hybrid search (BGE embeddings + BM25), cross-encoder
reranking and citation checks run in this Space. Answers are written by an
open-source model (gpt-oss-120b) through Groq's API, because free hosting has no GPU.
The full project also runs completely locally on a single GPU.
