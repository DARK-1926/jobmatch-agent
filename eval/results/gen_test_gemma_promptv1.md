# Generation eval: test split

Command: `python -m eval.gen_eval --split test` · 2026-11-25 15:38 UTC · commit 2f41017 · generator gemma4:e2b · judge gemini-3.5-flash · 22 queries × top-3 jobs

| Metric | Value |
|---|---|
| Schema-valid calls (after retries) | 22/22 = 1.000 |
| Retries used (total) | 0 |
| Calls failed after 2 retries | 0 |
| Evidence quotes grounded verbatim | 116/138 = 0.841 |
| Match-call latency p50 / p95 | 10322 ms / 11236 ms |
| Tokens per match call (mean) | 4026 |
| Queries lost to API errors | 0 [] |
| Judge scores obtained | 20/20 sampled (of 66); 3 by gemini-3.5-flash, 17 by gemini-3.5-flash-lite (`python -m eval.rejudge`) after 429 quota errors |
| Judge mean relevance (1-5) | 4.80 |
| Judge mean specificity (1-5) | 4.90 |
| Judge mean no_hallucination (1-5) | 4.70 |

Cost: token counts above; per-token price depends on the provider/tier and is not computed here.
