import pytest

from app.retrieval.rrf import rrf


def test_hand_computed_scores() -> None:
    # k=60: doc 1 is rank 1 in A and rank 2 in B -> 1/61 + 1/62
    out = dict(rrf([[1, 2, 3], [2, 1]], k=60))
    assert out[1] == pytest.approx(1 / 61 + 1 / 62)
    assert out[2] == pytest.approx(1 / 62 + 1 / 61)
    assert out[3] == pytest.approx(1 / 63)


def test_doc_in_both_lists_beats_doc_in_one() -> None:
    ranked = [d for d, _ in rrf([[10, 20], [30, 20]], k=60)]
    assert ranked[0] == 20


def test_ties_broken_by_id_and_duplicates_counted_once() -> None:
    assert [d for d, _ in rrf([[5, 5, 3]], k=0)] == [5, 3]
    assert [d for d, _ in rrf([[2], [1]], k=60)] == [1, 2]


def test_small_k_favours_top_ranks() -> None:
    # with k=0 rank 1 in one list (1.0) beats rank 2 in two lists (0.5 + 0.5 = 1.0 -> tie, id decides)
    assert dict(rrf([[1, 2], [3, 2]], k=0))[2] == pytest.approx(1.0)


def test_empty_and_bad_k() -> None:
    assert rrf([], k=60) == []
    with pytest.raises(ValueError):
        rrf([[1]], k=-1)
