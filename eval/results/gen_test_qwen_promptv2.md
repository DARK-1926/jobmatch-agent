# Generation eval: test split

Command: `python -m eval.gen_eval --split test` · 2026-11-25 17:54 UTC · commit 2f41017 · generator qwen2.5:7b · judge gemini-3.5-flash-lite · 22 queries × top-3 jobs

| Metric | Value |
|---|---|
| Schema-valid calls (after retries) | 22/22 = 1.000 |
| Retries used (total) | 0 |
| Calls failed after 2 retries | 0 |
| Evidence quotes grounded verbatim | 50/61 = 0.820 |
| Match-call latency p50 / p95 | 19096 ms / 33096 ms |
| Tokens per match call (mean) | 2831 |
| Queries lost to API errors | 0 [] |
| Judge scores obtained | 20/20 sampled (of 48) |
| Judge mean relevance (1-5) | 4.20 |
| Judge mean specificity (1-5) | 4.20 |
| Judge mean no_hallucination (1-5) | 3.40 |

Cost: token counts above; per-token price depends on the provider/tier and is not computed here.
