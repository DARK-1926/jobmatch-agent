# Interview prep: 20 questions in plain words

**1. What does the project do, in one sentence?**
You tell a chat agent what job you want; it searches real postings, ranks them for you, and explains each match with quotes copied from the posting.

**2. Why hybrid search instead of only embeddings?**
- Embeddings catch meaning ("frontend" ≈ "React developer") but can miss exact words like a company name or "Werkstudent".
- Keyword search (Postgres full-text search) is the opposite.
- Combining them was best on my test set: nDCG@10 0.781 for hybrid vs 0.749 for dense and 0.649 for keyword. Only the gap over keyword is clearly outside the confidence intervals, though.

**3. What is RRF and why not a weighted sum of scores?**
- Reciprocal Rank Fusion gives each document `1/(k + rank)` from each list and adds them up.
- It uses only ranks, because cosine similarity and `ts_rank_cd` are on different scales, and a weighted sum would need re-tuning whenever either score's spread changes.
- In my ablation, k from 1 to 100 barely changed nDCG (0.721–0.748), so I kept the default of 60.

**4. What is HNSW and what is the recall/speed trade-off?**
- HNSW is a graph index for approximate nearest-neighbour search.
- `ef_search` sets how many candidates it explores: higher means better recall but slower.
- On my 992 jobs every value from 10 to 200 already matched exact search, and Postgres even preferred an exact scan for filtered queries. The trade-off only matters at roughly 100k+ rows, where filtered queries also need pgvector's iterative scan.

**5. How do you keep the index fresh without re-embedding everything?**
- Each posting gets a hash of its meaningful fields.
- Same hash: only `last_seen_at` is updated.
- Different hash: the row is updated, and `embedded_hash ≠ content_hash` marks it for re-embedding.
- Postings missing from a fetch are set inactive, but only if the fetch returned something, because an empty fetch is probably an outage.
- A real refresh re-embedded 702 rows and skipped the 296 unchanged ones.

**6. How does the agent loop work?**
- The model receives the tools and decides which to call.
- I run each call inside a database savepoint, log it, and send the result back.
- A tool error goes back as `{"error": ...}` so the model can correct itself.
- The loop stops when the model answers without calling a tool, or at an iteration cap (default 6).

**7. How does memory work?**
- Preferences live in a table, one row per user and key; list values merge.
- Old messages get folded into a rolling summary once there are more than N, so prompts stay bounded.
- A returning user (same browser session id) gets their preferences applied to ranking automatically. There is a test for this across two connections.

**8. What happens when the LLM returns invalid JSON?**
- Pydantic validates the output.
- On failure, I send the exact validation errors back and ask for corrected JSON, up to 2 retries.
- Retries and final failures are counted.
- That counting found a real bug: qwen2.5 wrote reasons as plain strings. Showing a JSON example in the prompt cut its retries from 34 to 3.

**9. What is "grounding" here and how do you check it?**
- Each reason must include a quote copied from the posting.
- After normalising whitespace and case, I check whether the quote is literally in the job text. No LLM is involved, so it's cheap and objective.
- The best run had 89.3% of quotes grounded, and ungrounded quotes are flagged in the UI.

**10. Why not just use an LLM judge for hallucination?**
- The judge was too lenient: it gave 4.70/5 for "no hallucination" on a run where about 11% of quotes weren't in the posting.
- Use deterministic checks where possible, and LLM judges for subjective things like relevance.

**11. How did you build the relevance labels?**
- Pooling: for each query, I took the union of the top-10 from every system, shuffled it, and hid which system found what.
- Then I graded each job 0/1/2 by hand: 393 judgments for the test split, in about 55 minutes.

**12. Why pooling?**
- Labelling all 992 jobs for 44 queries is impossible by hand.
- Pooling labels every job that any system would show, so comparisons between those systems are fair.
- The cost: a new system that finds jobs outside the pool is penalised. My embedding-model ablation shows this (80% of model B's results were never judged).

**13. What biases does your evaluation have?**
- It's small (22 test queries, so wide CIs).
- The dev labels came from a keyword script that matched my own grades only 61% of the time.
- The queries are mine.
- The data skews to German postings.
- The judge was never checked against humans.

**14. How do you avoid tuning on the test set?**
- Queries are split into dev and test within each category.
- Ablations and prompt changes are compared on dev; test is reported once.
- One honest slip: I first noticed the qwen format bug on 4 test queries. I then measured the fix on dev and documented the slip.

**15. How is personalisation done?**
- The re-rank adds weighted features from the user's saved profile and their 👍/👎 votes on top of retrieval rank.
- It lifted test nDCG@10 from 0.781 to 0.818, but the CIs overlap, so I don't claim it's significant yet.

**16. How do you explain a ranking to the user?**
Every result carries `contributions`, for example `semantic +0.40, remote +0.05, feedback +0.07`, so the user sees exactly why it's placed where it is. The weights are in config, not hidden in a model.

**17. What makes the backend reliable?**
- Pydantic settings.
- Numbered SQL migrations.
- JSON logs with request IDs.
- A per-session rate limit.
- Health and readiness endpoints.
- Timeouts and retries for the LLM and source APIs.
- Savepoints so a failing tool can't corrupt a turn.
- CI that runs lint, types and an end-to-end test with a fake LLM and no network.

**18. What would change at 100× scale (~100k jobs, many users)?**
- HNSW with iterative scan for filtered queries.
- Batch embedding on a GPU worker.
- Rate limiting and sessions in Redis.
- Several API replicas.
- Partitioning `events` and `messages` by time.
- Caching query embeddings.
- A paid LLM tier, or a small local model with a cross-encoder re-ranker.

**19. What went wrong while building it?**
- Gemini's free tier ran out (about 20 requests a day), and older models weren't available to my key.
- My first guess about qwen's retries (context window) was wrong; the Ollama logs disproved it.
- Celery's Redis dependency versions clashed.
- I logged each of these and fixed or documented it.

**20. What would you do next?**
- Human-label the dev split.
- Run the judge spot-check.
- Add a cross-encoder re-ranker with an ablation.
- Handle German text search properly.
- Deploy it and collect real feedback.
