"""Explainable ranking: score = sum(weight * feature), every feature in [0, 1] (blocklist subtracts).

Each job gets a dict of named contributions so the UI and the agent can say *why* it ranked.
"""
from dataclasses import dataclass, field
from typing import Any

from app.config import Settings, get_settings

SENIORITY_ORDER = ["intern", "junior", "mid", "senior", "lead"]


@dataclass
class Profile:
    roles: list[str] = field(default_factory=list)
    skills: list[str] = field(default_factory=list)
    locations: list[str] = field(default_factory=list)
    remote: bool | None = None
    seniority: str | None = None
    salary_min: int | None = None
    blocklist: list[str] = field(default_factory=list)  # company names or words to avoid

    @classmethod
    def from_prefs(cls, prefs: dict[str, Any]) -> "Profile":
        return cls(**{k: v for k, v in prefs.items() if k in cls.__dataclass_fields__})


def _text(job: dict[str, Any]) -> str:
    return f"{job['title']} {' '.join(job.get('tags') or [])} {job.get('description_clean', '')}".lower()


def _fraction_found(words: list[str], text: str) -> float:
    if not words:
        return 0.0
    return sum(1 for w in words if w.lower() in text) / len(words)


def features(job: dict[str, Any], semantic: float, p: Profile, feedback: float = 0.0) -> dict[str, float]:
    """semantic: retrieval score scaled to [0,1] by the caller. feedback: in [-1, 1]."""
    text = _text(job)
    title = job["title"].lower()
    f = {
        "semantic": semantic,
        "roles": 1.0 if any(r.lower() in title for r in p.roles) else 0.0,
        "skills": _fraction_found(p.skills, text),
        "location": 1.0 if any(loc.lower() in (job.get("location") or "").lower() for loc in p.locations) else 0.0,
        "remote": 0.0,
        "seniority": 0.0,
        "salary": 0.0,
        "feedback": max(-1.0, min(1.0, feedback)),
        "blocklist": 0.0,
    }
    if p.remote is not None:
        f["remote"] = 1.0 if bool(job.get("remote")) == p.remote else 0.0
    if p.seniority and job.get("seniority") in SENIORITY_ORDER and p.seniority in SENIORITY_ORDER:
        gap = abs(SENIORITY_ORDER.index(job["seniority"]) - SENIORITY_ORDER.index(p.seniority))
        f["seniority"] = {0: 1.0, 1: 0.5}.get(gap, 0.0)
    if p.salary_min and job.get("salary_max"):
        f["salary"] = 1.0 if job["salary_max"] >= p.salary_min else 0.0
    company = (job.get("company") or "").lower()
    if any(b.lower() == company or b.lower() in title for b in p.blocklist):
        f["blocklist"] = 1.0
    return f


def weights(s: Settings | None = None) -> dict[str, float]:
    s = s or get_settings()
    return {"semantic": s.w_semantic, "roles": s.w_roles, "skills": s.w_skills, "location": s.w_location,
            "remote": s.w_remote, "seniority": s.w_seniority, "salary": s.w_salary,
            "feedback": s.w_feedback, "blocklist": -s.w_blocklist}


def score(feats: dict[str, float], w: dict[str, float]) -> tuple[float, dict[str, float]]:
    contributions = {name: round(w[name] * value, 4) for name, value in feats.items()}
    return round(sum(contributions.values()), 4), contributions


def rank(jobs: list[dict[str, Any]], semantic: dict[int, float], p: Profile,
         feedback: dict[int, float] | None = None, w: dict[str, float] | None = None) -> list[dict[str, Any]]:
    """Return jobs sorted by score, each with 'rank_score' and 'contributions'."""
    w = w or weights()
    feedback = feedback or {}
    out = []
    for job in jobs:
        total, contrib = score(features(job, semantic.get(job["id"], 0.0), p, feedback.get(job["id"], 0.0)), w)
        out.append({**job, "rank_score": total, "contributions": contrib})
    return sorted(out, key=lambda j: (-j["rank_score"], j["id"]))


def rank_scaled(ids: list[int]) -> dict[int, float]:
    """Turn a retrieval order into a [0,1] semantic feature: 1.0 for rank 1, falling linearly."""
    n = len(ids)
    return {doc_id: 1.0 - i / n for i, doc_id in enumerate(ids)} if n else {}
