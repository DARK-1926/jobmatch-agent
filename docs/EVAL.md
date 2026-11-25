# Evaluation

Every number here was copied from a result file in `eval/results/`, written by the command shown next to it.

## Setup
- **Snapshot:** 992 active jobs frozen on 25 Nov 2026 (`eval/snapshot/jobs.jsonl`, `META.json`, commit 2f41017). Evals run against a separate database built from it (`eval/evaldb.py`), never the live index.
- **Queries:** 44 in `eval/queries.jsonl`, across 6 categories (exact role 8, skill 8, location/remote 8, seniority 6, vague 6, adversarial 8: typos, German/French, one-word queries). Each category is split alternately into **dev (22)** and **test (22)**. Each query also has a fixed synthetic profile, used by `hybrid+personal`.
- **Pooling:** for each query, the union of the top-10 from dense, keyword, hybrid and hybrid+personal, frozen in `eval/pools.jsonl`, shuffled with the method hidden (`eval/label.py`). That makes 797 judgments (dev 404, test 393).
- **Labels:**
  - **Human:** the student graded all **393 test-split judgments** by hand (0/1/2) in `eval/label.py`, taking 55.4 minutes, about 3 s per label.
  - **Script:** the **dev split has only labels from the student's own keyword script** (`labeler: "script"`, 797 rows). On the 154 jobs graded both ways, the script matched the human grade exactly on 94 (61%). So dev numbers are only good enough for *relative* tuning decisions. They are never presented as human-judged.
- **Metrics:** Recall@5/10, nDCG@10 (graded gain), MRR (relevant = grade ≥ 1). 95% CIs come from a bootstrap over queries (2000 resamples, seed 0). `eval/metrics.py` has unit tests with hand-computed values (`tests/test_metrics.py`).

## Retrieval: test split, human labels (reported once)
`python -m eval.run_eval --split test --labeler human` · 2026-11-25 14:29 UTC · commit 2f41017 · 22 queries · bge-small-en-v1.5 · RRF k=60

| System | Recall@5 | Recall@10 | nDCG@10 | MRR | p50 ms |
|---|---|---|---|---|---|
| dense | 0.321 [0.290, 0.354] | 0.582 [0.534, 0.636] | 0.749 [0.696, 0.802] | 0.977 [0.932, 1.000] | 34.9 |
| keyword | 0.275 [0.236, 0.316] | 0.471 [0.392, 0.550] | 0.649 [0.549, 0.744] | 0.932 [0.864, 1.000] | 1.8 |
| hybrid | 0.328 [0.296, 0.364] | 0.625 [0.571, 0.685] | 0.781 [0.723, 0.840] | 0.955 [0.886, 1.000] | 36.3 |
| hybrid+personal | 0.333 [0.300, 0.370] | 0.642 [0.587, 0.702] | 0.818 [0.766, 0.868] | 0.977 [0.932, 1.000] | 46.2 |

How to read this:
- Hybrid beats keyword clearly; their nDCG@10 CIs barely overlap.
- Hybrid vs dense and personal vs hybrid point the right way, but **the CIs overlap**, so with 22 queries we cannot claim those gains are real.
- Recall@5 is low for every system because many queries have more than 5 relevant jobs in the pool, so it is capped well below 1.
- unjudged@10 = 0.00 for all four systems, because every system's top-10 was in the pool.
- The same test queries scored with the *script* labels rank keyword much lower (nDCG@10 0.574) and hybrid's MRR lower (0.856). The labeller changes the conclusions, which is why only human labels are used for the test numbers.

## Retrieval ablations (dev split, script labels: relative comparisons only)
`python -m eval.run_eval --split dev --labeler script` · 2026-11-25 13:58 UTC · commit 2f41017

**RRF k:** nDCG@10 for hybrid is 0.721 (k=1), 0.741 (k=10), 0.748 (k=30), 0.747 (k=60) and 0.747 (k=100). All the CIs overlap heavily, so k does not matter here, and the default **k=60 is kept** (no tuning gain to claim).

**HNSW ef_search** (recall of HNSW top-10 against exact top-10, index forced with `enable_seqscan=off`):

| ef_search | recall vs exact@10 | p50 ms | p95 ms |
|---|---|---|---|
| 10 | 1.000 | 3.55 | 4.03 |
| 20 | 1.000 | 2.92 | 3.55 |
| 40 | 1.000 | 2.68 | 2.81 |
| 100 | 1.000 | 2.74 | 3.33 |
| 200 | 1.000 | 2.59 | 2.97 |

At 992 rows, every ef_search value already returns the exact top-10, and the latency differences are noise. The trade-off only appears at much larger sizes (see DESIGN.md).

**Embedding model A vs B:** dense nDCG@10 is 0.635 for bge-small-en-v1.5 and 0.115 for all-MiniLM-L6-v2, and hybrid is 0.747 vs 0.455. **This comparison is biased against B:** the pool was built with model A, and 80% of MiniLM's dense top-10 was never labelled (counted as not relevant). The conclusion is only that B is "not better", not "6× worse".

## Generation (match explanations)
Command: `python -m eval.gen_eval --split <split>` (driven by `bash scripts/gen_matrix.sh`). Run on 25 Nov 2026 on uncommitted changes on top of commit 2f41017, committed in the Phase 5 commit. Each query explains its top-3 `hybrid+personal` jobs.
Generators ran locally on Ollama (RTX 4050 6 GB). Gemini's free tier allowed only 20 requests a day for gemini-2.5-flash, and gemini-2.5-pro and 2.5-flash-lite returned 404 for this account. The judge is Gemini (a different model family from both generators), scoring 20 random samples per run (seed 42) against `eval/rubric.md`.

**Final test-split results (prompt v2):**

| Metric | gemma4:e2b | qwen2.5:7b |
|---|---|---|
| Schema-valid after ≤2 retries | 20/22 (0.909) | **22/22 (1.000)** |
| Retries used / failed calls | 5 / 2 | **0 / 0** |
| Evidence quotes grounded verbatim | **108/121 (0.893)** | 50/61 (0.820) |
| Match-call latency p50 / p95 | **11.4 s / 35.5 s** | 19.1 s / 33.1 s |
| Tokens per match call (mean) | 5442 | 2831 |
| Judge relevance / specificity / no-hallucination (1–5, n=20) | **4.70 / 4.90 / 4.70** | 4.20 / 4.20 / 3.40 |
| Judge model | gemini-3.5-flash-lite | gemini-3.5-flash-lite |

Files: `eval/results/gen_test_gemma_promptv2.md`, `gen_test_qwen_promptv2.md` (plus `.jsonl` with every sample).
Cost: only token counts are recorded. Local Ollama costs no API fees; Gemini judge calls ran on the free tier.

**Reading it:**
- gemma4:e2b quotes the posting more faithfully and is faster.
- qwen2.5:7b never broke the schema but grounds fewer quotes, and the judge rates its hallucination clearly worse (3.40).
- The default local generator stays **gemma4:e2b**.
- The deterministic quote check and the LLM judge disagree on scale. Even the best run has 13 of 121 quotes (about 11%) not found in the posting, while the judge gives 4.70/5 for no-hallucination. The judge is lenient about invented quotes, which is why grounding is checked with code, not an LLM.
- **Human spot-check of the judge: not run** (`python -m eval.spot_check`), so judge–human agreement is unknown.

## Eval-driven improvements
### 1. Show the output shape as a JSON example (helped qwen, mixed for gemma)
- **Problem seen:** qwen2.5:7b needed 31 retries on the 22 test queries. Recording the validation errors (added to `matcher.py`) showed every failing attempt wrote `reasons` as plain strings instead of `{claim, evidence_quote}` objects (18 of 18 errors in a 4-query sample). **Caveat:** this diagnosis used 4 test-split queries; the before/after below was then measured on dev.
- **Hypothesis:** the prompt described the shape in prose (`reasons (1-3 items of {claim, evidence_quote})`); a concrete JSON example removes the ambiguity.
- **Change:** `MATCH_PROMPT_VERSION=2` adds a JSON example and the line "each reason is an OBJECT, never a plain string" (`app/agent/matcher.py`).
- **Result for qwen2.5:7b on dev** (`gen_dev_qwen_promptv1.md` vs `gen_dev_qwen_promptv2.md`):

| qwen2.5:7b, dev | v1 (prose) | v2 (JSON example) |
|---|---|---|
| Schema-valid | 21/22 | 22/22 |
| Retries / failed | 34 / 1 | 3 / 0 |
| Grounded quotes | 79/116 (0.681) | 58/70 (0.829) |
| Latency p50 / p95 | 72.6 s / 103.9 s | 23.5 s / 35.0 s |
| Tokens per call | 8381 | 3205 |

- **Side effect on gemma4:e2b** (test split, v1 run 15:38 UTC vs v2 run 17:42 UTC):
  - schema-valid fell from 22/22 to 20/22 (retries 0 → 5, 2 failures);
  - grounding rose from 116/138 (0.841) to 108/121 (0.893).
- **Verdict:** a clear win for qwen and a trade-off for gemma. v2 is kept as the default because it removes the worst failure mode. One prompt does not fit every model, and the gemma regression is listed as a known problem.

### 2. "The 4k context window truncates qwen's prompt" (hypothesis rejected)
- **Hypothesis:** `ollama ps` showed qwen2.5:7b with a 4,096-token context (gemma had 16,384), so its ~4k-token prompt was being cut off, causing the retries.
- **Check:** the Ollama server log showed `truncated = 0` on every request, with prompts of 1,651–3,969 tokens. Only 2 of the last 40 requests filled the context while generating, and one triggered a context shift.
- **Verdict:** **wrong**, at most a minor factor. Recording the real validation errors (improvement 1) found the actual cause. Lesson: log the error, don't guess from symptoms.

### 3. Pool personalised results too (evaluation-method fix)
`hybrid+personal` re-ranks a 50-job candidate pool, so its top-10 can contain jobs that none of the three base modes returned. Pooling only those three modes would count those jobs as not relevant without anyone judging them. The pool therefore includes the `hybrid+personal` top-10 (`eval/label.py`); this was done before any human labelling. Result: unjudged@10 = 0.00 for every system on the test split.

## Known limits of this evaluation
- **Small:** 22 test queries give wide CIs. Small differences are not claimed.
- **Labels:** human labels exist only for the test split; the dev split's script labels agree with a human 61% of the time.
- **Pooling bias:** systems that were not in the pool (e.g. model B) are penalised by unjudged results.
- **Judge:** 20 samples per run, Gemini free tier. The earlier v1 gemma run's judging is split between gemini-3.5-flash (3) and gemini-3.5-flash-lite (17) after quota errors; the final v2 runs used flash-lite only. The 20-sample human spot-check of the judge (`python -m eval.spot_check`) has **not been run**, so judge–human agreement is unknown.
