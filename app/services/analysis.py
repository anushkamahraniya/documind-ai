"""Summaries, key points, comparisons and field extraction.

All of these need the language model. Without it they fail with a clear
message rather than return something fake.
"""

from __future__ import annotations

import json
import re
import time
from typing import TYPE_CHECKING

from sqlalchemy.orm import Session

from app.generation.answer import normalize_citations, strip_invalid_citations, verify_citations
from app.generation.prompts import (
    COMPARE_SYSTEM,
    EXTRACT_SYSTEM,
    KEY_POINTS_SYSTEM,
    SUMMARY_SYSTEM,
    build_messages,
)
from app.retrieval.filters import authorized_document_ids
from app.services.passages import WORD_BUDGET, AnalysisError
from app.services.passages import document_passages as _passages_for
from app.services.passages import fit_budget as _fit_budget
from app.services.rag import citation_payload
from app.services.retrieval import Passage

if TYPE_CHECKING:
    from app.services.context import AppContext

__all__ = ["AnalysisError", "compare", "extract", "summarize"]


def _run(ctx: AppContext, system: str, passages: list[Passage], task: str, max_new_tokens: int = 600) -> dict:
    llm = ctx.models.require_llm()
    t0 = time.perf_counter()
    raw = normalize_citations(llm.generate(build_messages(system, passages, task), max_new_tokens=max_new_tokens))
    report = verify_citations(raw, [p.text for p in passages])
    return {
        "content": strip_invalid_citations(raw, report.invalid),
        "mode": "generated",
        "citations": citation_payload(passages, report.cited, report.support),
        "warnings": (["Removed citations to sources that were not provided."] if report.invalid else []),
        "meta": {"latency_ms": round((time.perf_counter() - t0) * 1000), "model": ctx.settings.llm_name},
    }


def summarize(ctx: AppContext, db: Session, owner_id: int, doc_id: str, key_points: bool = False) -> dict:
    doc, passages = _passages_for(db, owner_id, doc_id)
    used = _fit_budget(passages, WORD_BUDGET)
    task = (f"Extract the key points of the document '{doc.filename}'." if key_points
            else f"Summarise the document '{doc.filename}'.")
    result = _run(ctx, KEY_POINTS_SYSTEM if key_points else SUMMARY_SYSTEM, used, task)
    result["meta"]["coverage"] = {"used_chunks": len(used), "total_chunks": len(passages)}
    if len(used) < len(passages):
        result["warnings"].append(
            f"The document is long: this is based on {len(used)} evenly spaced sections out of {len(passages)}."
        )
    return result


def compare(ctx: AppContext, db: Session, owner_id: int, doc_ids: list[str], focus: str | None) -> dict:
    if not 2 <= len(set(doc_ids)) <= 4:
        raise AnalysisError("Select between 2 and 4 documents to compare.")
    per_doc_budget = WORD_BUDGET // len(doc_ids)
    selected: list[Passage] = []
    names = []
    for doc_id in dict.fromkeys(doc_ids):
        doc, passages = _passages_for(db, owner_id, doc_id)
        names.append(doc.filename)
        if focus:
            # Find the parts of this document that matter most for the comparison.
            ranked = ctx.retrieval.retrieve(db, owner_id, focus, [doc_id], mode="hybrid", rerank=True).passages
            passages = sorted(ranked[:4], key=lambda p: p.chunk_index) or passages
        selected.extend(_fit_budget(passages, per_doc_budget))
    task = "Compare these documents: " + ", ".join(names) + "."
    if focus:
        task += f" Focus on: {focus}"
    return _run(ctx, COMPARE_SYSTEM, selected, task, max_new_tokens=700)


def _parse_json_object(text: str) -> dict | None:
    match = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if not match:
        return None
    try:
        value = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


def extract(ctx: AppContext, db: Session, owner_id: int, doc_ids: list[str], fields: list[str]) -> dict:
    fields = [f.strip() for f in fields if f.strip()][:12]
    if not fields:
        raise AnalysisError("Add at least one field to extract.")
    allowed = authorized_document_ids(db, owner_id, doc_ids or None, None)
    if not allowed:
        raise AnalysisError("No indexed documents selected.")
    # Search once per field, so each field gets its own best evidence.
    seen: dict[str, Passage] = {}
    for f in fields:
        for p in ctx.retrieval.retrieve(db, owner_id, f, allowed, mode="hybrid", rerank=True).passages[:2]:
            seen.setdefault(p.chunk_id, p)
    passages = list(seen.values())[:10]

    task = "Extract these fields: " + json.dumps(fields)
    result = _run(ctx, EXTRACT_SYSTEM, passages, task, max_new_tokens=500)
    parsed = _parse_json_object(result["content"])
    rows = []
    if parsed is None:
        result["warnings"].append("The model did not return valid JSON; showing its raw output.")
    else:
        for f in fields:
            item = parsed.get(f) or {}
            value = item.get("value") if isinstance(item, dict) else item
            source = item.get("source") if isinstance(item, dict) else None
            n = int(source[1:]) if isinstance(source, str) and re.fullmatch(r"S\d+", source) else None
            if n is not None and not 1 <= n <= len(passages):
                n = None
            rows.append({"field": f, "value": None if value in (None, "", "null") else str(value), "source": n})
        cited = sorted({r["source"] for r in rows if r["source"]})
        result["citations"] = citation_payload(passages, cited, {})
    result["fields"] = rows
    return result
