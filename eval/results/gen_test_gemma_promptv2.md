# Generation eval: test split

Command: `python -m eval.gen_eval --split test` · 2026-11-25 17:42 UTC · commit 2f41017 · generator gemma4:e2b · judge gemini-3.5-flash-lite · 22 queries × top-3 jobs

| Metric | Value |
|---|---|
| Schema-valid calls (after retries) | 20/22 = 0.909 |
| Retries used (total) | 5 |
| Calls failed after 2 retries | 2 |
| Evidence quotes grounded verbatim | 108/121 = 0.893 |
| Match-call latency p50 / p95 | 11369 ms / 35543 ms |
| Tokens per match call (mean) | 5442 |
| Queries lost to API errors | 0 [] |
| Judge scores obtained | 20/20 sampled (of 48) |
| Judge mean relevance (1-5) | 4.70 |
| Judge mean specificity (1-5) | 4.90 |
| Judge mean no_hallucination (1-5) | 4.70 |

Cost: token counts above; per-token price depends on the provider/tier and is not computed here.
