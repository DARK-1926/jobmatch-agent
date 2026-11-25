"""Reciprocal Rank Fusion: combine ranked lists using ranks only, not raw scores.

score(d) = sum over lists of 1 / (k + rank_in_list(d)), rank starting at 1.
Ranks are used because cosine distance and ts_rank_cd are on different scales.
"""


def rrf(ranked_lists: list[list[int]], k: int = 60) -> list[tuple[int, float]]:
    if k < 0:
        raise ValueError("k must be >= 0")
    scores: dict[int, float] = {}
    for ranked in ranked_lists:
        seen: set[int] = set()
        for rank, doc_id in enumerate(ranked, start=1):
            if doc_id in seen:  # count a document once per list
                continue
            seen.add(doc_id)
            scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (k + rank)
    # Sort by score, then by id so ties are deterministic.
    return sorted(scores.items(), key=lambda x: (-x[1], x[0]))
