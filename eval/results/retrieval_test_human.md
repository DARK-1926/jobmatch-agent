# Retrieval eval: test split (human labels)

Command: `python -m eval.run_eval --split test --labeler human` · date 2026-11-25 14:29 UTC · commit 2f41017 · 22 queries · human labels · snapshot eval/snapshot (META.json) · model BAAI/bge-small-en-v1.5 · RRF k=60

Values: mean [95% bootstrap CI over queries, 2000 resamples, seed 0]. Unjudged results count as not relevant.

### Main systems

| System | Recall@5 | Recall@10 | nDCG@10 | MRR | unjudged@10 | p50 ms |
|---|---|---|---|---|---|---|
| dense | 0.321 [0.290, 0.354] | 0.582 [0.534, 0.636] | 0.749 [0.696, 0.802] | 0.977 [0.932, 1.000] | 0.00 | 34.9 |
| keyword | 0.275 [0.236, 0.316] | 0.471 [0.392, 0.550] | 0.649 [0.549, 0.744] | 0.932 [0.864, 1.000] | 0.00 | 1.8 |
| hybrid | 0.328 [0.296, 0.364] | 0.625 [0.571, 0.685] | 0.781 [0.723, 0.840] | 0.955 [0.886, 1.000] | 0.00 | 36.3 |
| hybrid+personal | 0.333 [0.300, 0.370] | 0.642 [0.587, 0.702] | 0.818 [0.766, 0.868] | 0.977 [0.932, 1.000] | 0.00 | 46.2 |

### Same systems scored with script labels (reported separately, not used for decisions)

| System | Recall@5 | Recall@10 | nDCG@10 | MRR | unjudged@10 | p50 ms |
|---|---|---|---|---|---|---|
| dense | 0.376 [0.335, 0.422] | 0.607 [0.542, 0.674] | 0.693 [0.626, 0.760] | 0.932 [0.864, 1.000] | 0.00 | 32.6 |
| keyword | 0.276 [0.204, 0.356] | 0.451 [0.354, 0.549] | 0.574 [0.447, 0.700] | 0.758 [0.591, 0.909] | 0.00 | 1.5 |
| hybrid | 0.366 [0.319, 0.421] | 0.672 [0.611, 0.741] | 0.758 [0.676, 0.833] | 0.856 [0.735, 0.955] | 0.00 | 36.4 |
