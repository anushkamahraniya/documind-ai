"""Retrieve -> gate on evidence -> generate -> check citations."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from baseline.prompts import INSUFFICIENT, build_messages, check_citations
from baseline.retrievers import SearchResult

NO_EVIDENCE_MESSAGE = (
    "I could not find enough evidence in the provided documents to answer this question."
)


class Retriever(Protocol):
    def search(self, query: str, top_k: int) -> list[SearchResult]: ...


class Generator(Protocol):
    def generate(self, messages: list[dict[str, str]]) -> str: ...


@dataclass
class Answer:
    question: str
    text: str
    sources: list[SearchResult]  # the passages actually shown to the LLM, in [S1..Sn] order
    insufficient_evidence: bool
    cited: list[int] = field(default_factory=list)
    invalid_citations: list[int] = field(default_factory=list)

    @property
    def uncited(self) -> bool:
        """True if the model answered but cited nothing."""
        return not self.insufficient_evidence and not self.cited


def select_evidence(results: list[SearchResult], min_score: float) -> list[SearchResult]:
    return [r for r in results if r.score >= min_score]


def answer_question(
    question: str,
    retriever: Retriever,
    generator: Generator | None,
    top_k: int,
    min_score: float,
) -> Answer:
    evidence = select_evidence(retriever.search(question, top_k), min_score)

    # Gate 1: retrieval found nothing convincing, so the LLM is never called.
    if not evidence:
        return Answer(question, NO_EVIDENCE_MESSAGE, [], insufficient_evidence=True)

    # Retrieval-only mode (no LLM loaded).
    if generator is None:
        return Answer(question, "", evidence, insufficient_evidence=False)

    raw = generator.generate(build_messages(question, evidence))

    # Gate 2: the LLM read the evidence and judged it insufficient.
    if INSUFFICIENT in raw:
        return Answer(question, NO_EVIDENCE_MESSAGE, evidence, insufficient_evidence=True)

    cited, invalid = check_citations(raw, len(evidence))
    return Answer(question, raw, evidence, False, cited, invalid)
