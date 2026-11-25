# Retrieval eval: dev split (script labels)

Command: `python -m eval.run_eval --split dev --labeler script` · date 2026-11-25 13:58 UTC · commit 2f41017 · 22 queries · script labels · snapshot eval/snapshot (META.json) · model BAAI/bge-small-en-v1.5 · RRF k=60

Values: mean [95% bootstrap CI over queries, 2000 resamples, seed 0]. Unjudged results count as not relevant.

### Main systems

| System | Recall@5 | Recall@10 | nDCG@10 | MRR | unjudged@10 | p50 ms |
|---|---|---|---|---|---|---|
| dense | 0.323 [0.271, 0.374] | 0.540 [0.447, 0.635] | 0.635 [0.528, 0.742] | 0.879 [0.750, 0.977] | 0.00 | 36.5 |
| keyword | 0.256 [0.192, 0.318] | 0.446 [0.336, 0.552] | 0.572 [0.434, 0.702] | 0.750 [0.583, 0.902] | 0.00 | 2.1 |
| hybrid | 0.338 [0.287, 0.386] | 0.606 [0.505, 0.705] | 0.741 [0.628, 0.843] | 0.924 [0.803, 1.000] | 0.00 | 38.9 |
| hybrid+personal | 0.405 [0.342, 0.467] | 0.733 [0.655, 0.815] | 0.847 [0.767, 0.914] | 0.960 [0.881, 1.000] | 0.02 | 55.4 |

### Ablation: RRF k (dev)

| System | Recall@5 | Recall@10 | nDCG@10 | MRR | unjudged@10 | p50 ms |
|---|---|---|---|---|---|---|
| hybrid k=1 | 0.323 [0.273, 0.370] | 0.602 [0.509, 0.691] | 0.718 [0.612, 0.809] | 0.924 [0.818, 1.000] | 0.00 | 36.1 |
| hybrid k=10 | 0.338 [0.287, 0.386] | 0.597 [0.502, 0.687] | 0.734 [0.621, 0.830] | 0.924 [0.803, 1.000] | 0.00 | 35.2 |
| hybrid k=30 | 0.338 [0.287, 0.386] | 0.606 [0.505, 0.705] | 0.740 [0.625, 0.843] | 0.924 [0.803, 1.000] | 0.00 | 34.6 |
| hybrid k=60 | 0.338 [0.287, 0.386] | 0.606 [0.505, 0.705] | 0.741 [0.628, 0.843] | 0.924 [0.803, 1.000] | 0.00 | 40.7 |
| hybrid k=100 | 0.342 [0.291, 0.390] | 0.606 [0.505, 0.705] | 0.742 [0.628, 0.843] | 0.924 [0.803, 1.000] | 0.00 | 40.1 |

### HNSW ef_search vs recall and latency (overlap with exact top-10)

Plan used: `jobs_embedding_hnsw`

| ef_search | recall vs exact@10 | p50 ms | p95 ms |
|---|---|---|---|
| 10 | 1.000 | 2.56 | 4.00 |
| 20 | 1.000 | 3.28 | 4.64 |
| 40 | 1.000 | 2.54 | 3.06 |
| 100 | 1.000 | 2.62 | 3.07 |
| 200 | 1.000 | 3.64 | 5.36 |
