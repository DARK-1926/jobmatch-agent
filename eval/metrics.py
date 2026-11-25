"""Retrieval metrics with graded labels (0 = not relevant, 1 = partly, 2 = relevant).

A job counts as "relevant" for Recall and MRR when its grade >= 1.
nDCG uses the grade as gain with the standard log2 discount.
"""
import math
import random
from collections.abc import Callable, Sequence


def recall_at_k(ranked: Sequence[int], grades: dict[int, int], k: int) -> float:
    relevant = {d for d, g in grades.items() if g >= 1}
    if not relevant:
        return 0.0
    return len(relevant & set(ranked[:k])) / len(relevant)


def mrr(ranked: Sequence[int], grades: dict[int, int]) -> float:
    for i, d in enumerate(ranked, start=1):
        if grades.get(d, 0) >= 1:
            return 1.0 / i
    return 0.0


def dcg(gains: Sequence[float]) -> float:
    return sum(g / math.log2(i + 1) for i, g in enumerate(gains, start=1))


def ndcg_at_k(ranked: Sequence[int], grades: dict[int, int], k: int) -> float:
    ideal = dcg(sorted(grades.values(), reverse=True)[:k])
    if ideal == 0:
        return 0.0
    return dcg([grades.get(d, 0) for d in ranked[:k]]) / ideal


def bootstrap_ci(values: Sequence[float], n: int = 2000, seed: int = 0,
                 stat: Callable[[Sequence[float]], float] = lambda v: sum(v) / len(v)) -> tuple[float, float, float]:
    """Mean and 95% percentile bootstrap CI over queries. Fixed seed so `make eval` is reproducible."""
    if not values:
        return (0.0, 0.0, 0.0)
    rng = random.Random(seed)
    boots = sorted(stat([rng.choice(values) for _ in values]) for _ in range(n))
    return (stat(values), boots[int(0.025 * n)], boots[int(0.975 * n) - 1])
