import pytest
from pydantic import ValidationError

from app.schemas import MatchResult, quote_is_grounded

TEXT = "We build APIs in Python.\n  You will   work with  PostgreSQL and Redis."


def test_valid_match() -> None:
    m = MatchResult.model_validate({"job_id": 1, "score": 80,
                                    "reasons": [{"claim": "Uses Python", "evidence_quote": "APIs in Python"}]})
    assert m.dealbreakers == [] and m.missing_skills == []


@pytest.mark.parametrize("bad", [
    {"job_id": 1, "score": 101, "reasons": [{"claim": "abc", "evidence_quote": "abc"}]},  # score > 100
    {"job_id": 1, "score": 50, "reasons": []},  # needs at least one reason
    {"job_id": "x", "score": 50, "reasons": [{"claim": "abc", "evidence_quote": "abc"}]},
    {"job_id": 1, "score": 50, "reasons": [{"claim": "abc"}]},  # missing quote
])
def test_invalid_match(bad: dict) -> None:  # type: ignore[type-arg]
    with pytest.raises(ValidationError):
        MatchResult.model_validate(bad)


def test_grounding_normalises_whitespace_and_case() -> None:
    assert quote_is_grounded("work with PostgreSQL and redis", TEXT)
    assert quote_is_grounded('"APIs in Python."', TEXT)  # surrounding quotes/period ignored


def test_grounding_rejects_paraphrase() -> None:
    assert not quote_is_grounded("work with Postgres and Redis", TEXT)
    assert not quote_is_grounded("   ", TEXT)
