"""End-to-end check with the real models: index the demo files, ask the demo questions.

Uses a temporary data folder, so your real database isn't touched. Prints answers,
citations, rerank scores and timings, handy for tuning RAG_MIN_RERANK_SCORE.

Usage: python scripts/smoke_test.py [--no-llm]
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import textwrap
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402

from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-llm", action="store_true")
    args = parser.parse_args()

    tmp = Path(tempfile.mkdtemp(prefix="documind-smoke-"))
    settings = Settings(
        raw_dir=tmp / "raw", processed_dir=tmp / "processed",
        database_url=f"sqlite:///{(tmp / 'smoke.db').as_posix()}", qdrant_path=str(tmp / "qdrant"),
        warmup_models=False, llm_enabled=not args.no_llm, secret_key="smoke-test-secret-key-0123456789abcdef",
    )
    t0 = time.perf_counter()
    try:
        with TestClient(create_app(settings, synchronous_ingestion=True)) as client:
            r = client.post("/api/auth/demo")
            r.raise_for_status()
            h = {"Authorization": f"Bearer {r.json()['access_token']}"}
            print(f"Demo workspace indexed in {time.perf_counter() - t0:.1f}s (includes model loading)")
            for d in client.get("/api/documents", headers=h).json():
                print(f"  {d['filename']:32} {d['status']:8} chunks={d['num_chunks']:<3} pages={d['num_pages']} {d['error'] or ''}")

            questions = json.loads((settings.demo_data_dir / "manifest.json").read_text())["questions"]
            questions.append("Summarize the key findings in my uploaded documents.")
            for q in questions:
                t = time.perf_counter()
                msg = client.post("/api/chat", headers=h, json={"content": q}).json()["assistant_message"]
                print("\n" + "=" * 100)
                print(f"Q: {q}\nmode={msg['mode']}  latency={time.perf_counter() - t:.1f}s")
                print(textwrap.indent(msg["content"], "  "))
                for w in msg["meta"].get("warnings", []):
                    print(f"  ! {w}")
                for c in msg["citations"]:
                    print(f"  {'*' if c['cited'] else ' '}[S{c['n']}] {c['filename']:28} {c['page_label'] or '':8} "
                          f"rerank={c['rerank_score']} dense={c['dense_score']} bm25={c['bm25_score']} support={c['support']}")

            print("\n" + client.get("/api/system/status").text)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
