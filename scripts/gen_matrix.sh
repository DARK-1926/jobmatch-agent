#!/usr/bin/env bash
# Generation-eval runs behind docs/EVAL.md: prompt v1 vs v2 on dev (qwen), then final test runs (v2).
# Generators run on local Ollama; judge is Gemini (JUDGE_MODEL). Usage: bash scripts/gen_matrix.sh
set -u
export LLM_BASE_URL=http://localhost:11434/v1 JUDGE_MODEL=gemini-3.5-flash-lite
PY=.venv/Scripts/python
run() {  # run <model> <prompt_version> <split> <judge_max> <name>
  LLM_MODEL=$1 MATCH_PROMPT_VERSION=$2 $PY -m eval.gen_eval --split $3 --judge-max $4 > eval/results/$5.log 2>&1
  cp eval/results/generation_$3.md eval/results/$5.md; cp eval/results/generation_$3.jsonl eval/results/$5.jsonl
  echo "== $5"; grep -E "^\| (Schema|Retries|Calls failed|Evidence|Match-call|Judge)" eval/results/$5.md
}
run qwen2.5:7b 1 dev 0 gen_dev_qwen_promptv1
run qwen2.5:7b 2 dev 0 gen_dev_qwen_promptv2
run gemma4:e2b 2 test 20 gen_test_gemma_promptv2
run qwen2.5:7b 2 test 20 gen_test_qwen_promptv2
