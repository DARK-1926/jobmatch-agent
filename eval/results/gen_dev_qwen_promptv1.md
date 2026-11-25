# Generation eval: dev split

Command: `python -m eval.gen_eval --split dev` · 2026-11-25 17:24 UTC · commit 2f41017 · generator qwen2.5:7b · judge gemini-3.5-flash-lite · 22 queries × top-3 jobs

| Metric | Value |
|---|---|
| Schema-valid calls (after retries) | 21/22 = 0.955 |
| Retries used (total) | 34 |
| Calls failed after 2 retries | 1 |
| Evidence quotes grounded verbatim | 79/116 = 0.681 |
| Match-call latency p50 / p95 | 72586 ms / 103874 ms |
| Tokens per match call (mean) | 8381 |
| Queries lost to API errors | 0 [] |
| Judge scores obtained | 0/0 sampled (of 59) |

Cost: token counts above; per-token price depends on the provider/tier and is not computed here.
