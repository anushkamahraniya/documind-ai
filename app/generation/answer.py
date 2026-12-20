"""Citation checks for generated answers, and the no-LLM fallback."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.retrieval.bm25 import tokenize

_CITATION = re.compile(r"\[S(\d+)\]")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+|\n+")
_CITATION_GROUP = re.compile(r"\[\s*S\d+(?:\s*[,;]\s*S?\d+)+\s*\]")
_CITATION_SEPARATOR = re.compile(r"(\[S\d+\])\s*[,;]\s*(?=\[S\d+\])")


def normalize_citations(answer: str) -> str:
    """Rewrite '[S2, S3]' and '[S1], [S2]' as '[S2][S3]' and '[S1][S2]'."""
    answer = _CITATION_GROUP.sub(lambda m: "".join(f"[S{n}]" for n in re.findall(r"\d+", m.group(0))), answer)
    return _CITATION_SEPARATOR.sub(r"\1", answer)


def _sentences_with_citations(answer: str) -> list[tuple[str, list[int]]]:
    """Split into sentences. A bit that is only citations sticks to the sentence before it."""
    out: list[tuple[str, list[int]]] = []
    for part in _SENTENCE_END.split(answer):
        part = part.strip()
        if not part:
            continue
        numbers = [int(m) for m in _CITATION.findall(part)]
        text = _CITATION.sub("", part).strip(" ,;.-*")
        if numbers and not text and out:
            prev_text, prev_numbers = out[-1]
            out[-1] = (prev_text, prev_numbers + numbers)
        else:
            out.append((text, numbers))
    return out


@dataclass
class CitationReport:
    cited: list[int] = field(default_factory=list)  # valid source numbers, first-seen order
    invalid: list[int] = field(default_factory=list)  # cited numbers that were never provided
    support: dict[int, float] = field(default_factory=dict)  # lexical support per cited source
    uncited_sentences: int = 0


def verify_citations(answer: str, source_texts: list[str], weak_threshold: float = 0.3) -> CitationReport:
    """Check citations exist, and score how well each cited passage backs its sentence.

    Support is the share of the sentence's words found in its passages. It's a rough
    check: it catches citations to unrelated text, not subtle changes in meaning.
    """
    report = CitationReport()
    n = len(source_texts)
    source_tokens = [set(tokenize(t)) for t in source_texts]
    best: dict[int, float] = {}

    for sentence, numbers in _sentences_with_citations(answer):
        content = set(tokenize(sentence))
        if not numbers:
            # Headings ("Similarities:") and very short lines don't need citations.
            if len(content) >= 4 and not sentence.endswith(":") and not sentence.lower().startswith("inference"):
                report.uncited_sentences += 1
            continue
        valid = [k for k in numbers if 1 <= k <= n]
        for k in numbers:
            if k in valid:
                if k not in report.cited:
                    report.cited.append(k)
            elif k not in report.invalid:
                report.invalid.append(k)
        if valid and content:
            covered = set().union(*(source_tokens[k - 1] for k in valid))
            ratio = len(content & covered) / len(content)
            for k in valid:
                best[k] = max(best.get(k, 0.0), ratio)

    report.support = {k: round(v, 2) for k, v in best.items()}
    return report


def strip_invalid_citations(answer: str, invalid: list[int]) -> str:
    """Drop citations to sources that were never given."""
    if not invalid:
        return answer
    return _CITATION.sub(lambda m: "" if int(m.group(1)) in invalid else m.group(0), answer)


def extractive_answer(question: str, source_texts: list[str], max_items: int = 3) -> str:
    """No-LLM fallback: quote the best-matching sentence from each top passage.

    Nothing is generated. Every line is copied straight from a document.
    """
    query_terms = set(tokenize(question))
    lines = []
    for i, text in enumerate(source_texts[:max_items], start=1):
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if len(s.split()) >= 4]
        if not sentences:
            continue
        best = max(sentences, key=lambda s: len(query_terms & set(tokenize(s))))
        lines.append(f'- "{best}" [S{i}]')
    return "\n".join(lines)
