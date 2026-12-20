"""Answers questions from the user's own documents."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import Document
from app.generation.answer import (
    extractive_answer,
    normalize_citations,
    strip_invalid_citations,
    verify_citations,
)
from app.generation.prompts import (
    INSUFFICIENT,
    OVERVIEW_SYSTEM,
    QA_SYSTEM,
    build_messages,
    build_rewrite_messages,
)
from app.retrieval.bm25 import tokenize
from app.retrieval.filters import authorized_document_ids
from app.services.passages import WORD_BUDGET, document_passages, fit_budget
from app.services.retrieval import Passage
from app.services.smalltalk import build_chat_messages, build_general_messages, fallback_reply, small_talk_kind

if TYPE_CHECKING:
    from app.services.context import AppContext

NO_DOCUMENTS = (
    "You don't have any ready documents to answer from yet. Add a document on the Documents page, "
    "or if you picked specific documents for this chat, choose different ones."
)
NOT_FOUND = (
    "I couldn't find enough evidence in your documents to answer this. "
    "Try asking in a different way, or include more documents."
)
WEAK_SUPPORT = 0.3


@dataclass
class RagAnswer:
    content: str
    mode: str  # generated | extractive | insufficient
    citations: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    meta: dict = field(default_factory=dict)


def citation_payload(passages: list[Passage], cited: list[int], support: dict[int, float]) -> list[dict]:
    return [
        {"n": i, "cited": i in cited, "support": support.get(i), **p.to_dict()}
        for i, p in enumerate(passages, start=1)
    ]


_OVERVIEW = re.compile(
    r"\b(summari[sz]e|summary|overview|key (findings|points|takeaways|themes)|main (points|findings|topics|ideas)"
    r"|what (are|is) (in )?(my|these|the) (documents?|files?))\b",
    re.IGNORECASE,
)
_OVERVIEW_VOCAB = {"summarize", "summarise", "summary", "overview", "key", "findings", "points", "takeaways",
                   "themes", "main", "topics", "ideas", "uploaded", "files", "file", "everything", "all", "brief",
                   "short", "quick", "give", "provide", "write"}
MAX_OVERVIEW_DOCS = 6


def is_overview_request(question: str) -> bool:
    """True for requests like "summarise my documents" that name no topic.

    There's nothing for search to match, so they're answered from every document in
    scope instead of the top-ranked passages.
    """
    if not _OVERVIEW.search(question):
        return False
    topic_words = [t for t in tokenize(question) if t not in _OVERVIEW_VOCAB]
    return len(topic_words) <= 1


def _overview(ctx: AppContext, db: Session, owner_id: int, allowed: list[str], llm) -> RagAnswer:
    docs = db.scalars(
        select(Document).where(Document.id.in_(allowed)).order_by(Document.created_at.desc()).limit(MAX_OVERVIEW_DOCS)
    ).all()
    budget = min(400, WORD_BUDGET // max(len(docs), 1))
    passages: list[Passage] = []
    outline = []
    for number, doc in enumerate(docs, start=1):
        # A document's first passages usually say what it's about, and a small model
        # does better with a few per document than with all of them.
        chosen = fit_budget(document_passages(db, owner_id, doc.id)[1], budget)[:2]
        first = len(passages) + 1
        passages.extend(chosen)
        ids = f"S{first}" if len(chosen) == 1 else f"S{first}-S{first + len(chosen) - 1}"
        outline.append(f"{number}. {doc.filename} (sources {ids})")
    warnings = []
    if len(allowed) > len(docs):
        warnings.append(f"Overview covers the {len(docs)} most recent of {len(allowed)} documents in scope.")

    if llm is None:
        firsts: dict[str, int] = {}
        for i, p in enumerate(passages, start=1):
            firsts.setdefault(p.doc_id, i)
        lines = []
        for i in firsts.values():
            p = passages[i - 1]
            sentence = re.split(r"(?<=[.!?])\s+", p.text.strip())[0]
            lines.append(f'- **{p.filename}**: "{sentence}" [S{i}]')
        warnings.append("The language model is not available, so this is NOT a generated summary: "
                        "it quotes the opening sentence of each document.")
        return RagAnswer("\n".join(lines), "extractive", citation_payload(passages, list(firsts.values()), {}), warnings)

    task = (f"There are exactly {len(docs)} documents:\n" + "\n".join(outline) +
            f"\n\nWrite exactly {len(docs)} bullets, one per document, in this order. Start directly with the first bullet.")
    raw = normalize_citations(llm.generate(build_messages(OVERVIEW_SYSTEM, passages, task), max_new_tokens=700))
    report = verify_citations(raw, [p.text for p in passages])
    return RagAnswer(strip_invalid_citations(raw, report.invalid), "generated",
                     citation_payload(passages, report.cited, report.support), warnings)


def _standalone_query(ctx: AppContext, llm, history: list[tuple[str, str]], question: str) -> str:
    """Turn a follow-up ("what about remote work?") into a standalone search query."""
    if not history:
        return question
    if llm is not None:
        rewritten = llm.generate(build_rewrite_messages(history, question), max_new_tokens=64)
        rewritten = rewritten.strip().strip('"').splitlines()[0] if rewritten.strip() else ""
        if 3 <= len(rewritten) <= 300:
            return rewritten
    previous = next((text for role, text in reversed(history) if role == "user"), "")
    return f"{previous} {question}" if len(question.split()) < 8 else question


def _small_talk(ctx: AppContext, db: Session, kind: str, message: str, history: list[tuple[str, str]],
                allowed: list[str], t0: float) -> RagAnswer:
    """A conversational reply: no retrieval, no document facts, no citations."""
    names = list(db.scalars(
        select(Document.filename).where(Document.id.in_(allowed)).order_by(Document.created_at.desc()).limit(5)
    )) if allowed else []
    llm = ctx.models.llm()
    content = ""
    if llm is not None:
        reply = llm.generate(build_chat_messages(history, message, names, len(allowed)), max_new_tokens=120)
        # A citation here would point at nothing, so use the fallback reply instead.
        content = "" if re.search(r"\[S\d+\]", reply) else reply.strip()
    if not content:
        content = fallback_reply(kind, len(allowed))
    return RagAnswer(content, "chat", meta={
        "route": "chat", "model": ctx.settings.llm_name if llm else None,
        "latency_ms": round((time.perf_counter() - t0) * 1000), "authorized_documents": len(allowed),
    })


def _general(llm, question: str, history: list[tuple[str, str]]) -> RagAnswer | None:
    """Answer from the model's own knowledge when the documents don't cover it.

    Marked as mode "general", so the UI says it isn't from the user's documents.
    None if the language model isn't available.
    """
    if llm is None:
        return None
    reply = llm.generate(build_general_messages(history, question), max_new_tokens=512)
    reply = re.sub(r"\s?\[S\d+\]", "", reply).strip()
    return RagAnswer(reply, "general") if reply else None


def answer_question(
    ctx: AppContext,
    db: Session,
    owner_id: int,
    question: str,
    history: list[tuple[str, str]] | None = None,
    document_ids: list[str] | None = None,
    collection_ids: list[int] | None = None,
) -> RagAnswer:
    t0 = time.perf_counter()
    allowed = authorized_document_ids(db, owner_id, document_ids, collection_ids)

    if kind := small_talk_kind(question):
        return _small_talk(ctx, db, kind, question, history or [], allowed, t0)

    llm = ctx.models.llm()
    if not allowed:
        answer = _general(llm, question, history or []) or RagAnswer(NO_DOCUMENTS, "insufficient")
        answer.meta = {"route": answer.mode, "latency_ms": round((time.perf_counter() - t0) * 1000),
                       "authorized_documents": 0}
        return answer

    if is_overview_request(question):
        answer = _overview(ctx, db, owner_id, allowed, llm)
        answer.meta = {"route": "overview", "model": ctx.settings.llm_name if llm else None,
                       "latency_ms": round((time.perf_counter() - t0) * 1000), "authorized_documents": len(allowed)}
        return answer

    query = _standalone_query(ctx, llm, history or [], question)
    result = ctx.retrieval.retrieve(db, owner_id, query, allowed, mode="hybrid", rerank=True)
    evidence = ctx.retrieval.select_evidence(result)
    warnings = list(result.warnings)
    meta = {"route": "retrieval", "retrieval": result.diagnostics(), "model": ctx.settings.llm_name if llm else None}

    def done(answer: RagAnswer) -> RagAnswer:
        answer.meta = {**meta, "latency_ms": round((time.perf_counter() - t0) * 1000)}
        answer.warnings = warnings + answer.warnings
        return answer

    def not_in_documents(checked: list[dict]) -> RagAnswer:
        # Not in the documents: answer from general knowledge (clearly labelled),
        # or, with no language model, say so and show the closest passages.
        if general := _general(llm, question, history or []):
            general.meta = {**meta, "route": "general", "latency_ms": round((time.perf_counter() - t0) * 1000)}
            return general
        return done(RagAnswer(NOT_FOUND, "insufficient", checked))

    if not evidence:
        return not_in_documents(citation_payload(result.passages[:3], [], {}))

    texts = [p.text for p in evidence]
    if llm is None:
        content = extractive_answer(question, texts)
        warnings.append(
            "The language model is not available, so this is NOT a generated answer: "
            "it quotes the most relevant sentences found in your documents."
        )
        cited = [i for i in range(1, min(3, len(evidence)) + 1)]
        return done(RagAnswer(content, "extractive", citation_payload(evidence, cited, {})))

    # Ask only the rewritten question. Given both versions, the small model
    # tended to repeat the question instead of answering it.
    task = f"Question: {query}"
    raw = normalize_citations(llm.generate(build_messages(QA_SYSTEM, evidence, task)))

    if INSUFFICIENT in raw:
        return not_in_documents(citation_payload(evidence, [], {}))

    report = verify_citations(raw, texts)
    content = strip_invalid_citations(raw, report.invalid)
    own: list[str] = []
    if report.invalid:
        own.append(f"Removed citations to sources that were not provided: {', '.join(f'S{n}' for n in report.invalid)}.")
    if not report.cited:
        own.append("The answer contains no citations, so treat it as unsupported by your documents.")
    weak = [k for k, v in report.support.items() if v < WEAK_SUPPORT]
    if weak:
        own.append(f"Low word overlap between the answer and cited source(s) {', '.join(f'S{k}' for k in weak)}: verify them.")
    answer = RagAnswer(content, "generated", citation_payload(evidence, report.cited, report.support), own)
    meta["uncited_sentences"] = report.uncited_sentences
    return done(answer)
