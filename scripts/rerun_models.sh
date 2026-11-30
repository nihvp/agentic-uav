#!/usr/bin/env bash
# Re-analyse the captured scenes with other vision models, then score every system.
# Run on the VM host from the repo, with the stack up (scripts/run.sh).
#   scripts/rerun_models.sh                         gemma3:4b and qwen3-vl:8b-instruct
#   scripts/rerun_models.sh gemma3:4b               chosen models
# Each model writes experiments/paper/results/agentic_<model>.jsonl (resumable: re-run
# to finish an interrupted model) and the scorer rewrites results/summary.md.
# gemma3:4b is the paper's own local model; qwen3-vl:8b-instruct is the non-thinking
# build of the model used so far, so it isolates the cost of thinking.
set -euo pipefail
cd "$(dirname "$0")/.."

MODELS=("$@"); [[ ${#MODELS[@]} -gt 0 ]] || MODELS=(gemma3:4b qwen3-vl:8b-instruct)

for m in "${MODELS[@]}"; do
  echo "== pull $m"
  docker compose exec llm ollama pull "$m"
done

for m in "${MODELS[@]}"; do
  echo "== analyse $m"
  docker compose exec agent bash -c \
    "source /ws/install/setup.bash && python3 -m agentic_uav.experiment.analyse --system agentic --model '$m'"
done

echo "== score"
docker compose exec agent bash -c "source /ws/install/setup.bash && python3 -m agentic_uav.experiment.score"
echo "Summary: experiments/paper/results/summary.md"
