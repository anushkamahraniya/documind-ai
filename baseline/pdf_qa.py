"""Command-line PDF question answering.

Examples
--------
python -m baseline.pdf_qa --pdf data/raw/sample_handbook.pdf -q "How many days of leave per month?"
python -m baseline.pdf_qa --pdf data/raw/sample_handbook.pdf --retriever bm25 --no-llm -q "BM25 saturation"
python -m baseline.pdf_qa --pdf a.pdf --pdf b.pdf          # interactive mode
"""

from __future__ import annotations

import argparse
import sys
import textwrap
import time

from app.config import get_settings
from baseline.chunker import chunk_pages
from baseline.loader import load_pdf
from baseline.pipeline import Answer, answer_question


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    s = get_settings()
    p = argparse.ArgumentParser(description="Ask questions about PDF files.")
    p.add_argument("--pdf", action="append", required=True, help="PDF path (repeatable)")
    p.add_argument("-q", "--question", help="Ask one question and exit (omit for interactive mode)")
    p.add_argument("--retriever", choices=["dense", "bm25"], default="dense")
    p.add_argument("--top-k", type=int, default=s.top_k)
    p.add_argument("--chunk-size", type=int, default=s.chunk_size)
    p.add_argument("--overlap", type=int, default=s.chunk_overlap)
    p.add_argument("--min-score", type=float, default=None,
                   help=f"Evidence threshold (default: {s.min_dense_score} for dense, >0 for bm25)")
    p.add_argument("--no-llm", action="store_true", help="Show retrieved passages only")
    return p.parse_args(argv)


def _print_answer(answer: Answer, show_answer: bool) -> None:
    print("\n" + "=" * 78)
    print(f"Q: {answer.question}")
    print("-" * 78)

    if answer.insufficient_evidence:
        print(f"[!] INSUFFICIENT EVIDENCE: {answer.text}")
    elif show_answer:
        print(textwrap.fill(answer.text, 78, replace_whitespace=False))
        if answer.invalid_citations:
            print(f"[!] Answer cites sources that do not exist: {answer.invalid_citations}")
        if answer.uncited:
            print("[!] The answer contains no citations, so treat it as unsupported.")

    if answer.sources:
        print("\nEvidence:")
        for i, r in enumerate(answer.sources, start=1):
            mark = "*" if i in answer.cited else " "
            snippet = textwrap.shorten(r.chunk.text, 160, placeholder=" ...")
            print(f" {mark}[S{i}] {r.chunk.doc_name}  p.{r.chunk.page_number}  score={r.score:.3f}")
            print(f"       {snippet}")
    print("=" * 78)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    s = get_settings()

    t0 = time.perf_counter()
    pages = [page for path in args.pdf for page in load_pdf(path)]
    if not pages:
        print("No extractable text found (scanned PDFs need OCR, which comes in a later milestone).")
        return 1
    chunks = chunk_pages(pages, args.chunk_size, args.overlap)
    print(f"Loaded {len(pages)} pages -> {len(chunks)} chunks")

    if args.retriever == "dense":
        from baseline.retrievers import DenseRetriever

        print(f"Embedding chunks with {s.embedding_model} ...")
        retriever = DenseRetriever(chunks, s.embedding_model, s.embedding_query_instruction,
                                   s.device, s.embedding_batch_size)
        min_score = s.min_dense_score if args.min_score is None else args.min_score
    else:
        from baseline.retrievers import BM25Retriever

        retriever = BM25Retriever(chunks, s.bm25_k1, s.bm25_b)
        min_score = 1e-9 if args.min_score is None else args.min_score

    generator = None
    if not args.no_llm:
        from baseline.generator import HFChatGenerator

        print(f"Loading {s.llm_model} (4-bit={s.llm_load_in_4bit}) ...")
        generator = HFChatGenerator(s.llm_model, s.llm_load_in_4bit, s.llm_max_new_tokens)
    print(f"Ready in {time.perf_counter() - t0:.1f}s")

    def ask(question: str) -> None:
        t = time.perf_counter()
        answer = answer_question(question, retriever, generator, args.top_k, min_score)
        _print_answer(answer, show_answer=generator is not None)
        print(f"({time.perf_counter() - t:.2f}s)")

    if args.question:
        ask(args.question)
        return 0

    print("Interactive mode. Empty line or Ctrl+C to quit.")
    try:
        while question := input("\nQuestion> ").strip():
            ask(question)
    except (KeyboardInterrupt, EOFError):
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
