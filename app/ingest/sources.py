"""Fetchers for public job APIs. Each returns a list of JobRecord. See docs/DATA_SOURCES.md."""
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime

import httpx

from app.config import get_settings
from app.ingest.clean import guess_seniority, html_to_text

USER_AGENT = "jobmatch-agent/0.1 (student project; respects robots.txt)"

SOURCE_INFO = {
    "arbeitnow": ("https://www.arbeitnow.com/api/job-board-api", "Jobs from Arbeitnow (https://www.arbeitnow.com)"),
    "jobicy": ("https://jobicy.com/api/v2/remote-jobs", "Remote jobs from Jobicy (https://jobicy.com)"),
}


@dataclass
class JobRecord:
    external_id: str
    title: str
    company: str
    location: str
    remote: bool
    url: str
    description_raw: str
    tags: list[str] = field(default_factory=list)
    seniority: str | None = None
    salary_min: int | None = None
    salary_max: int | None = None
    posted_at: datetime | None = None

    @property
    def description_clean(self) -> str:
        return html_to_text(self.description_raw)


def _get(url: str, params: dict | None = None) -> dict:  # type: ignore[type-arg]
    """GET with timeout and a few retries with backoff (source APIs are flaky)."""
    s = get_settings()
    last: Exception | None = None
    for attempt in range(3):
        try:
            r = httpx.get(url, params=params, timeout=s.http_timeout_s, headers={"User-Agent": USER_AGENT})
            r.raise_for_status()
            return r.json()  # type: ignore[no-any-return]
        except (httpx.HTTPError, ValueError) as e:
            last = e
            time.sleep(2**attempt)
    raise RuntimeError(f"fetch failed: {url}: {last}")


def fetch_arbeitnow() -> list[JobRecord]:
    url, _ = SOURCE_INFO["arbeitnow"]
    out: list[JobRecord] = []
    for page in range(1, get_settings().arbeitnow_pages + 1):
        data = _get(url, {"page": page})
        for j in data.get("data", []):
            out.append(JobRecord(
                external_id=j["slug"],
                title=j["title"],
                company=j.get("company_name", ""),
                location=j.get("location", ""),
                remote=bool(j.get("remote")),
                url=j["url"],
                description_raw=j.get("description", ""),
                tags=list(j.get("tags", [])) + list(j.get("job_types", [])),
                seniority=guess_seniority(j["title"]),
                posted_at=datetime.fromtimestamp(j["created_at"], UTC) if j.get("created_at") else None,
            ))
        if not data.get("links", {}).get("next"):
            break
    return out


def _as_list(v: object) -> list[str]:
    if isinstance(v, list):
        return [str(x) for x in v]
    return [str(v)] if v else []


def fetch_jobicy() -> list[JobRecord]:
    url, _ = SOURCE_INFO["jobicy"]
    data = _get(url, {"count": get_settings().jobicy_count})
    out: list[JobRecord] = []
    for j in data.get("jobs", []):
        smin = j.get("salaryMin") or j.get("annualSalaryMin")
        smax = j.get("salaryMax") or j.get("annualSalaryMax")
        out.append(JobRecord(
            external_id=str(j["id"]),
            title=j["jobTitle"],
            company=j.get("companyName", ""),
            location=j.get("jobGeo", ""),
            remote=True,  # Jobicy only lists remote jobs
            url=j["url"],
            description_raw=j.get("jobDescription", ""),
            tags=_as_list(j.get("jobIndustry")) + _as_list(j.get("jobType")),
            seniority=guess_seniority(j["jobTitle"], j.get("jobLevel", "") or ""),
            salary_min=int(smin) if smin else None,
            salary_max=int(smax) if smax else None,
            posted_at=datetime.fromisoformat(j["pubDate"]) if j.get("pubDate") else None,
        ))
    return out


FETCHERS = {"arbeitnow": fetch_arbeitnow, "jobicy": fetch_jobicy}
