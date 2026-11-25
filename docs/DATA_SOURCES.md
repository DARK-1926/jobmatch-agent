# Data sources

Only public JSON APIs are used. No scraping of HTML pages, nothing behind a login, and no LinkedIn, Indeed or Naukri.
Each job card in the UI links to the original posting and shows the source's attribution line (from the `sources` table).

| Source | Endpoint | Used | Terms / robots checked (25 Nov 2026) | Attribution |
|---|---|---|---|---|
| Arbeitnow | `https://www.arbeitnow.com/api/job-board-api?page=N` | yes | The API's `meta.terms` field says it is "a free public API for jobs, please do not abuse" and asks for a link back. robots.txt: `Disallow:` is empty for `*`. | "Jobs from Arbeitnow (https://www.arbeitnow.com)" plus a link to each posting |
| Jobicy | `https://jobicy.com/api/v2/remote-jobs?count=100` | yes | The response's `friendlyNotice` asks that Jobicy be "clearly credited with a direct link to the source" and that apply buttons go to the original URL. robots.txt does not block `/api/v2/`. | "Remote jobs from Jobicy (https://jobicy.com)" plus the original job URL |
| Remotive | `https://remotive.com/api/remote-jobs` | **no** | robots.txt has `Disallow: /api/*`, and the API's legal notice limits redistribution. Rejected. | n/a |
| The Muse | `https://www.themuse.com/api/public/jobs` | **no** | Returned HTTP 403 with a Cloudflare bot challenge. We do not bypass bot detection, so it was rejected. | n/a |

## Fetch behaviour
- User-Agent `jobmatch-agent/0.1 (student project; respects robots.txt)`, a 20 s timeout, 3 tries with exponential backoff (`app/ingest/sources.py`).
- Arbeitnow: `ARBEITNOW_PAGES` pages (default 3, 300 per page). Jobicy: one request of `JOBICY_COUNT` (default 100).
- Default refresh every 6 hours (`REFRESH_MINUTES=360`). Both APIs update roughly hourly, so this stays well under any reasonable rate.

## Known biases
- Arbeitnow skews strongly towards Germany (many postings are in German), and Jobicy is remote-only. The index does not represent the Indian or US markets.
- Salary is rarely present. Arbeitnow gives none, and Jobicy only sometimes does.
- Seniority is guessed from title keywords (`app/ingest/clean.py::guess_seniority`), so many rows are NULL.

## What we store
Both the raw HTML (`description_raw`) and the cleaned text (`description_clean`, stripped with the stdlib HTML parser; `<script>`/`<style>` content is dropped). Evidence quotes are checked against the cleaned text.
