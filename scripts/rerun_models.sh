#!/usr/bin/env bash
# Analyse the captured scenes with the YOLO baseline and vision models, then score every
# system. Run on the VM host from the repo, with the stack up (scripts/run.sh).
#   scripts/rerun_models.sh                         gemma3:4b and qwen3-vl:8b-instruct
#   scripts/rerun_models.sh gemma3:4b               chosen models
#   CAPTURES=captures_hajj RESULTS=results_hajj scripts/rerun_models.sh
#                                                   the hajj_sar captures, scored apart
# Each system writes experiments/paper/$RESULTS/<system>.jsonl (resumable: re-run to
# finish an interrupted model or retry failed scenes; the rule baseline is skipped once
# done) and the scorer rewrites $RESULTS/summary.md.
# gemma3:4b is the paper's own local model; qwen3-vl:8b-instruct is the non-thinking
# build of the model used so far, so it isolates the cost of thinking.
set -uo pipefail
cd "$(dirname "$0")/.."

CAPTURES="${CAPTURES:-captures}"
RESULTS="${RESULTS:-results}"
DIRS="--captures /experiments/paper/${CAPTURES} --results /experiments/paper/${RESULTS}"
MODELS=("$@"); [[ ${#MODELS[@]} -gt 0 ]] || MODELS=(gemma3:4b qwen3-vl:8b-instruct)

exec_agent() {
  docker compose exec -T agent bash -c "source /ws/install/setup.bash && $*"
}

for m in "${MODELS[@]}"; do
  echo "== pull $m"
  docker compose exec llm ollama pull "$m" || { echo "pull $m failed" >&2; exit 1; }
done

failed=()
echo "== analyse rule (YOLO baseline)"
exec_agent "python3 -m agentic_uav.experiment.analyse --system rule $DIRS" || failed+=(rule)
for m in "${MODELS[@]}"; do
  echo "== analyse $m"
  exec_agent "python3 -m agentic_uav.experiment.analyse --system agentic --model '$m' $DIRS" || failed+=("$m")
done

echo "== score"
exec_agent "python3 -m agentic_uav.experiment.score --results /experiments/paper/${RESULTS}" || exit 1
echo "Summary: experiments/paper/${RESULTS}/summary.md"
if [[ ${#failed[@]} -gt 0 ]]; then
  echo "Incomplete: ${failed[*]} (re-run the same command to finish them, then it rescores)" >&2
  exit 1
fi
