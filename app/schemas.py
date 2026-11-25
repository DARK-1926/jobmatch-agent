"""Structured LLM output and the deterministic grounding check."""
from pydantic import BaseModel, Field

from app.ingest.clean import normalize_ws


class Reason(BaseModel):
    claim: str = Field(min_length=3)
    evidence_quote: str = Field(min_length=3, description="Verbatim text copied from the job posting")


class MatchResult(BaseModel):
    job_id: int
    score: int = Field(ge=0, le=100)
    reasons: list[Reason] = Field(min_length=1, max_length=5)
    dealbreakers: list[str] = Field(default_factory=list)
    missing_skills: list[str] = Field(default_factory=list)


class MatchList(BaseModel):
    matches: list[MatchResult]


def quote_is_grounded(quote: str, job_text: str) -> bool:
    """True if the quote appears verbatim in the job text after whitespace/case normalisation."""
    q = normalize_ws(quote).strip(" .\"'…")
    return bool(q) and q in normalize_ws(job_text)


def grounding_report(m: MatchResult, job_text: str) -> dict[str, int]:
    ok = sum(1 for r in m.reasons if quote_is_grounded(r.evidence_quote, job_text))
    return {"quotes": len(m.reasons), "grounded": ok}
