"""Ranking: hand-computed weighted sums and the effect of each named feature."""
import pytest

from app.ranking import Profile, features, rank, rank_scaled, score

W = {"semantic": 0.4, "roles": 0.15, "skills": 0.2, "location": 0.05, "remote": 0.05,
     "seniority": 0.05, "salary": 0.03, "feedback": 0.07, "blocklist": -1.0}


def job(i: int, title: str, **kw: object) -> dict:  # type: ignore[type-arg]
    base = {"id": i, "title": title, "company": f"Co{i}", "location": "Berlin", "remote": False,
            "seniority": None, "salary_max": None, "tags": [], "description_clean": ""}
    return {**base, **kw}


def test_hand_computed_score() -> None:
    p = Profile(roles=["backend"], skills=["python", "sql", "go"], remote=True, seniority="junior")
    j = job(1, "Junior Backend Engineer", remote=True, seniority="junior", description_clean="Python and SQL daily")
    f = features(j, semantic=0.5, p=p, feedback=1.0)
    assert f["skills"] == pytest.approx(2 / 3)
    total, contrib = score(f, W)
    # 0.4*0.5 + 0.15*1 + 0.2*(2/3) + 0 + 0.05*1 + 0.05*1 + 0 + 0.07*1 = 0.65333
    assert total == pytest.approx(0.6533, abs=1e-4)
    assert contrib["roles"] == 0.15 and contrib["blocklist"] == 0


def test_seniority_one_step_is_half() -> None:
    f = features(job(1, "Dev", seniority="mid"), 0, Profile(seniority="junior"))
    assert f["seniority"] == 0.5


def test_blocklist_sinks_a_job() -> None:
    jobs = [job(1, "Engineer", company="BadCorp"), job(2, "Engineer")]
    ranked = rank(jobs, {1: 1.0, 2: 0.1}, Profile(blocklist=["badcorp"]), w=W)
    assert [j["id"] for j in ranked] == [2, 1]
    assert ranked[1]["contributions"]["blocklist"] == -1.0


def test_feedback_can_reorder_close_jobs() -> None:
    jobs = [job(1, "A"), job(2, "B")]
    before = rank(jobs, {1: 0.6, 2: 0.55}, Profile(), w=W)
    after = rank(jobs, {1: 0.6, 2: 0.55}, Profile(), feedback={2: 1.0}, w=W)
    assert before[0]["id"] == 1 and after[0]["id"] == 2


def test_salary_only_counts_when_known() -> None:
    p = Profile(salary_min=50000)
    assert features(job(1, "x", salary_max=60000), 0, p)["salary"] == 1.0
    assert features(job(1, "x", salary_max=40000), 0, p)["salary"] == 0.0
    assert features(job(1, "x"), 0, p)["salary"] == 0.0


def test_rank_scaled() -> None:
    assert rank_scaled([7, 8, 9, 10]) == {7: 1.0, 8: 0.75, 9: 0.5, 10: 0.25}
    assert rank_scaled([]) == {}
