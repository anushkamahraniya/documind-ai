"""Reciprocal Rank Fusion: merge several ranked lists into one.

RRF(d) = sum over lists of 1 / (k + rank(d)), ranks starting at 1. It only uses
ranks, so BM25 and cosine scores can be mixed even though their scales differ.
"""

from __future__ import annotations


def reciprocal_rank_fusion(rankings: list[list[str]], k: int = 60) -> list[tuple[str, float]]:
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking, start=1):
            scores[item] = scores.get(item, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
