"""Metric values computed by hand in the comments."""
import math

import pytest

from eval.metrics import bootstrap_ci, mrr, ndcg_at_k, recall_at_k

GRADES = {1: 2, 2: 0, 3: 1, 4: 2}  # relevant (grade>=1): 1, 3, 4


def test_recall() -> None:
    assert recall_at_k([1, 2, 3], GRADES, 3) == pytest.approx(2 / 3)  # found 1 and 3 of {1,3,4}
    assert recall_at_k([2, 9], GRADES, 2) == 0.0
    assert recall_at_k([1], {5: 0}, 5) == 0.0  # no relevant docs


def test_mrr() -> None:
    assert mrr([2, 3, 1], GRADES) == pytest.approx(1 / 2)  # first relevant (3) at rank 2
    assert mrr([2, 9], GRADES) == 0.0


def test_ndcg() -> None:
    # ranked [3, 2, 1]: DCG = 1/log2(2) + 0/log2(3) + 2/log2(4) = 1 + 0 + 1 = 2
    # ideal gains [2, 2, 1]: 2/1 + 2/log2(3) + 1/2 = 2.5 + 1.26186 = 3.76186
    expected = 2 / (2.5 + 2 / math.log2(3))
    assert ndcg_at_k([3, 2, 1], GRADES, 3) == pytest.approx(expected)
    assert ndcg_at_k([1, 4, 3], GRADES, 3) == pytest.approx(1.0)


def test_bootstrap_is_deterministic_and_brackets_mean() -> None:
    vals = [0.0, 0.5, 1.0, 1.0]
    mean, lo, hi = bootstrap_ci(vals, n=500, seed=1)
    assert mean == pytest.approx(0.625)
    assert lo <= mean <= hi
    assert bootstrap_ci(vals, n=500, seed=1) == (mean, lo, hi)
    assert bootstrap_ci([1.0, 1.0]) == (1.0, 1.0, 1.0)
