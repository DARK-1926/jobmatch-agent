"""Agent loop, memory and structured output with the FakeLLM: no network."""
import json
from types import SimpleNamespace as NS

import pytest

from app.agent import memory
from app.agent.loop import run_agent
from app.agent.matcher import explain_matches
from app.db import connect
from app.ingest.pipeline import ingest_source
from app.ingest.sources import JobRecord
from app.llm import FakeLLM, _call, _resp


def rec(ext_id: str, title: str, desc: str, remote: bool = False) -> JobRecord:
    return JobRecord(external_id=ext_id, title=title, company=f"C{ext_id}", location="Berlin", remote=remote,
                     url=f"https://example.org/{ext_id}", description_raw=f"<p>{desc}</p>", tags=[])


@pytest.fixture
def index(clean_db: str) -> str:
    jobs = [rec("1", "Python Backend Intern", "You will build APIs in Python. We use FastAPI.", remote=True),
            rec("2", "Java Developer", "Spring Boot services. On-site in Berlin."),
            rec("3", "Python Data Engineer", "Python pipelines with Airflow. Remote friendly.", remote=True)]
    ingest_source("arbeitnow", fetch=lambda: jobs, db_url=clean_db)
    return clean_db


def test_agent_uses_tools_and_returns_grounded_matches(index: str) -> None:
    with connect(index) as c:
        out = run_agent(c, FakeLLM(), "user-aaaa1", "python backend internship")
        tools = [t["tool"] for t in out["tool_calls"]]
        assert tools == ["get_preferences", "search_jobs"]
        assert out["matches"] and out["matches"][0]["title"].startswith("Python")
        assert out["grounding"]["quotes"] > 0 and out["grounding"]["grounded"] == out["grounding"]["quotes"]
        assert out["match_retries"] == 0 and not out["match_failed"]
        logged = c.execute("SELECT count(*) AS n FROM tool_calls").fetchone()["n"]
        assert logged == 2


def test_preferences_survive_a_new_session(index: str) -> None:
    with connect(index) as c:
        run_agent(c, FakeLLM(), "user-bbbb1", "I only want remote python roles")
    with connect(index) as c:  # a new connection = a returning user
        assert memory.get_preferences(c, "user-bbbb1") == {"remote": True}
        out = run_agent(c, FakeLLM(), "user-bbbb1", "python")
        # remote preference is applied in ranking: on-site Java job never outranks remote ones
        assert all(m["remote"] for m in out["matches"][:2])
        assert out["matches"][0]["contributions"]["remote"] > 0


def test_iteration_cap_is_respected(index: str) -> None:
    with connect(index) as c:
        out = run_agent(c, FakeLLM(always_call_tools=True), "user-cccc1", "hi", max_iterations=3)
    assert out["hit_cap"] and len(out["tool_calls"]) == 3


def test_tool_errors_go_back_to_the_model(index: str) -> None:
    class BadToolLLM(FakeLLM):
        def create(self, model: str, messages: list, **kw: object) -> NS:  # type: ignore[override, type-arg]
            if kw.get("response_format"):
                return super().create(model, messages, **kw)
            tool_msgs = [m for m in messages if m.get("role") == "tool"]
            if not tool_msgs:
                return _resp(tool_calls=[_call("x", "get_job", {"job_id": 99999})])
            self.seen_error = json.loads(tool_msgs[-1]["content"]).get("error")
            return _resp(content="Sorry, that job does not exist.")

    llm = BadToolLLM()
    with connect(index) as c:
        out = run_agent(c, llm, "user-dddd1", "show job 99999")
        assert "no job with id" in llm.seen_error
        assert out["tool_calls"][0]["error"]
        assert c.execute("SELECT count(*) AS n FROM tool_calls WHERE error IS NOT NULL").fetchone()["n"] == 1


def test_invalid_json_is_retried_and_counted(index: str) -> None:
    with connect(index) as c:
        jobs = c.execute("SELECT id, title, description_clean FROM jobs ORDER BY id LIMIT 2").fetchall()
    ok = explain_matches(FakeLLM(bad_json_first=2), jobs, {}, "python")
    assert ok["retries"] == 2 and not ok["failed"] and len(ok["matches"]) == 2
    bad = explain_matches(FakeLLM(bad_json_first=3), jobs, {}, "python")
    assert bad["failed"] and bad["matches"] == [] and bad["retries"] == 2


def test_rolling_summary_kicks_in(index: str) -> None:
    with connect(index) as c:
        memory.ensure_user(c, "user-eeee1")
        conv = memory.get_or_create_conversation(c, "user-eeee1")
        for i in range(6):
            memory.add_message(c, conv, "user", f"message {i}")
        assert memory.roll_summary(c, conv, keep=4, summarize=memory.simple_summary)
        summary, recent = memory.load_history(c, conv)
    assert summary == "message 0 | message 1" and len(recent) == 4


def test_list_preferences_merge_and_bad_key_rejected(index: str) -> None:
    with connect(index) as c:
        memory.ensure_user(c, "user-ffff1")
        memory.save_preference(c, "user-ffff1", "skills", ["Python"])
        memory.save_preference(c, "user-ffff1", "skills", "SQL")
        assert memory.get_preferences(c, "user-ffff1")["skills"] == ["Python", "SQL"]
        with pytest.raises(ValueError):
            memory.save_preference(c, "user-ffff1", "favourite_colour", "blue")
