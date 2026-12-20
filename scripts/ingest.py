"""Command-line interface for the ingestion pipeline.

python scripts/ingest.py add data/samples/*.pdf [--strategy sentence] [--owner local]
python scripts/ingest.py list
python scripts/ingest.py show <doc_id> [--n 3]
python scripts/ingest.py reindex <doc_id> --strategy fixed
python scripts/ingest.py delete <doc_id>
"""

from __future__ import annotations

import argparse
import mimetypes
import sys
import textwrap
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # make "app" importable

from app.ingestion.pipeline import IngestionPipeline  # noqa: E402
from app.ingestion.validation import FileValidationError  # noqa: E402


def _pages(c: dict) -> str:
    if c["page_start"] is None:
        return "-"
    return str(c["page_start"]) if c["page_start"] == c["page_end"] else f"{c['page_start']}-{c['page_end']}"


def cmd_add(pipe: IngestionPipeline, args) -> int:
    failures = 0
    for path in args.files:
        path = Path(path)
        mime, _ = mimetypes.guess_type(path.name)
        try:
            result = pipe.ingest(path.name, path.read_bytes(), args.owner, mime, args.strategy)
        except FileValidationError as exc:
            print(f"REJECTED   {path.name}: {exc}")
            failures += 1
            continue
        r = result.record
        detail = f"{r.num_chunks} chunks" if r.error is None else f"error: {r.error}"
        print(f"{result.outcome.value.upper():10} {r.filename:28} {r.status.value:8} v{r.version}  "
              f"{detail}  id={r.doc_id}")
        failures += r.error is not None
    return 1 if failures else 0


def cmd_list(pipe: IngestionPipeline, args) -> int:
    docs = pipe.list_documents(args.owner)
    if not docs:
        print("No documents.")
        return 0
    print(f"{'doc_id':32}  {'file':28} {'type':5} {'status':8} {'ver':>3} {'pages':>5} {'chunks':>6}  strategy")
    for d in docs:
        print(f"{d.doc_id:32}  {d.filename:28} {d.file_type.value:5} {d.status.value:8} {d.version:>3} "
              f"{d.num_pages or '-':>5} {d.num_chunks:>6}  {d.chunk_strategy or '-'}")
    return 0


def cmd_show(pipe: IngestionPipeline, args) -> int:
    doc = pipe.get_document(args.doc_id, args.owner)
    chunks = pipe.get_chunks(args.doc_id, args.owner)
    print(f"{doc.filename}  ({doc.status.value}, {len(chunks)} chunks, strategy={doc.chunk_strategy})")
    for c in chunks[: args.n]:
        print(f"\n[{c['chunk_index']}] pages={_pages(c)} section={c['section']!r} words={c['n_words']}")
        print(textwrap.indent(textwrap.fill(c["text"], 90), "    "))
    return 0


def cmd_reindex(pipe: IngestionPipeline, args) -> int:
    r = pipe.reindex(args.doc_id, args.owner, args.strategy)
    print(f"{r.filename}: {r.status.value}, {r.num_chunks} chunks ({r.chunk_strategy})" +
          (f" error: {r.error}" if r.error else ""))
    return 0 if r.error is None else 1


def cmd_delete(pipe: IngestionPipeline, args) -> int:
    pipe.delete(args.doc_id, args.owner)
    print(f"Deleted {args.doc_id}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Document ingestion")
    parser.add_argument("--owner", default="local")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("add")
    p.add_argument("files", nargs="+")
    p.add_argument("--strategy", choices=["fixed", "sentence", "semantic"])
    p.set_defaults(func=cmd_add)

    sub.add_parser("list").set_defaults(func=cmd_list)

    p = sub.add_parser("show")
    p.add_argument("doc_id")
    p.add_argument("--n", type=int, default=3)
    p.set_defaults(func=cmd_show)

    p = sub.add_parser("reindex")
    p.add_argument("doc_id")
    p.add_argument("--strategy", choices=["fixed", "sentence", "semantic"])
    p.set_defaults(func=cmd_reindex)

    p = sub.add_parser("delete")
    p.add_argument("doc_id")
    p.set_defaults(func=cmd_delete)

    args = parser.parse_args(argv)
    try:
        return args.func(IngestionPipeline(), args)
    except KeyError as exc:
        print(exc.args[0])
        return 1


if __name__ == "__main__":
    sys.exit(main())
