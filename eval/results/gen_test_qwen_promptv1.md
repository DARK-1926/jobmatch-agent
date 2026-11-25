# Generation eval: test split

Command: `python -m eval.gen_eval --split test` · 2026-11-25 16:46 UTC · commit 2f41017 · generator qwen2.5:7b · judge gemini-3.5-flash-lite · 22 queries × top-3 jobs

| Metric | Value |
|---|---|
| Schema-valid calls (after retries) | 20/22 = 0.909 |
| Retries used (total) | 31 |
| Calls failed after 2 retries | 2 |
| Evidence quotes grounded verbatim | 62/115 = 0.539 |
| Match-call latency p50 / p95 | 66231 ms / 86555 ms |
| Tokens per match call (mean) | 7649 |
| Queries lost to API errors | 0 [] |
| Judge scores obtained | 20/20 sampled (of 59) |
| Judge mean relevance (1-5) | 4.10 |
| Judge mean specificity (1-5) | 3.80 |
| Judge mean no_hallucination (1-5) | 2.60 |

Cost: token counts above; per-token price depends on the provider/tier and is not computed here.
