# ADR-0024: Use local vision models only for the paper reproduction, with qwen3-vl:8b as the main agentic system

- **Status:** Accepted, amended 2026-11-24 (`--no-think` guard) and 2026-11-30 (added `gemma3:4b` and `qwen3-vl:8b-instruct` after the supervisor meeting)
- **Date:** 2026-11-23
- **Related:** ADR-0016 (general LLM model selection and thinking policy), ADR-0015 (provider-agnostic LLM interface), ADR-0006 (remote GPU VM with a local LLM), ADR-0005 (the `llm` Docker Compose service), ADR-0023 (offline analysis that calls the model), ADR-0025 (scoring of each model as its own system)
- **Evidence:** commits `8f40761`, `1f2cfc3`, `5af8747`, `48938b3`, `25cc155`; files `src/agentic_uav/agentic_uav/experiment/analyse.py`, `src/agentic_uav/agentic_uav/reasoning/llm_check.py`, `scripts/rerun_models.sh`, `compose.yaml`, `.env.example`, `src/agentic_uav_bringup/config/params.yaml`, `src/agentic_uav/test/test_analyse.py`, `docs/PAPER_REPRODUCTION.md`, `docs/PAPER_RESULTS.md`

## Context

The paper uses two LLM (large language model) reasoning layers: the cloud GPT-4 API (application programming interface) and
a local Gemma-3 4B (`docs/PAPER_REPRODUCTION.md`). Its agentic systems analyse the camera
image; that is how they find people YOLO (the object detector used as the rule-based
baseline) missed.

Constraints in this project:

- Since 2026-11-15 the stack runs on a remote VM (virtual machine) with one 16 GB NVIDIA GPU (graphics processor; an RTX
  5070 Ti, per `docs/PAPER_RESULTS.md`) shared by Gazebo, YOLO and the LLM. The LLM is
  served locally by Ollama (`compose.yaml`, service `llm`; ADR-0006).
- The model used up to then, `qwen3:14b`, reads text only. The 16 GB GPU cannot hold
  `qwen3:14b` and a separate vision model next to Gazebo and YOLO (commit `8f40761`).
- The thinking model turned out slow: 21.6 s per sample, about 2,100 completion tokens
  of thinking (`docs/PAPER_RESULTS.md`).

## Decision

**Local only.** No cloud GPT-4 tier is run. The first reproduction plan records this as
the project owner's decision ("local only"). The record does not state the reason.

**Main agentic system: `qwen3-vl:8b`** (Ollama, about 6 GB at 4-bit; vision, tool
calling and thinking). It became the default `LLM_MODEL` in `compose.yaml`,
`.env.example` and `params.yaml` on 2026-11-23, so one vision model serves both the
image analysis and the flight tools. It had to pass `llm_check` (tool call
`takeoff(altitude=5)`) and `llm_check --vision` (name the colour of a randomly coloured
circle) on the VM before adoption.

**Extra systems added after the 2026-11-30 supervisor meeting** (plan A1,
`scripts/rerun_models.sh`):

- `gemma3:4b`, the paper's own local model;
- `qwen3-vl:8b-instruct`, the non-thinking build of the main model, to isolate the cost
  of thinking.

Each model is a separate system with its own results file
(`results/agentic_<model>.jsonl`), run on the same 44 saved frames (ADR-0023).

**Request settings** (`analyse.py`, `VisionLLM`): Ollama's OpenAI-compatible API at
`http://127.0.0.1:11434/v1`, `temperature = 0.0`, `response_format = {"type":
"json_object"}` (JSON mode), timeout 300 s. A fixed system prompt states the mission and
asks for one JSON object with `person_detected`, `persons_count`, `confidence`,
`situation`, `emergency_description`, `surrounding_features` and `recommended_actions`
chosen from `NO_INTERVENTION`, `CONTINUE_MONITORING`, `HOVER_AND_OBSERVE`,
`LAND_AND_DEPLOY_RESCUE_KIT`, `ALERT_EMERGENCY_SERVICES`. The user message carries the
YOLO boxes and the image.

**`--no-think` guard.** `--no-think` sends `reasoning_effort: "none"` and writes to
`agentic_<model>_nothink.jsonl`. If the untimed warm-up reply still contains thinking
text, `analyse.py` stops with exit code 2 and points to an instruct build.

## Alternatives considered

- **GPT-4 cloud tier, as in the paper.** Not run, by the project owner's decision.
- **`qwen3:14b`** (the text-only model used up to Phase 3). Rejected for the
  reproduction because it cannot read the image.
- **Fallbacks `qwen2.5vl:7b` and `gemma3:12b`** (the latter has vision but no tool
  calling). Listed in `docs/PAPER_REPRODUCTION.md`; not needed because `qwen3-vl:8b`
  passed both checks.
- **Turning thinking off on `qwen3-vl:8b`** with `reasoning_effort: "none"` (`1f2cfc3`).
  It did not work: the run thought just as much (8817 chars, 23.2 s). The docs conclude
  that `qwen3-vl:8b` behaves as the Thinking build, which has no off switch. Replaced by
  the separate `qwen3-vl:8b-instruct` system.
- Not evaluated: a cloud tier through the Gemini provider that already exists in the
  code (`llm.provider: gemini` in `params.yaml`). The record does not show it being
  considered for the reproduction.

## Consequences

### Positive

- No API keys, cost or network dependence for the experiment; everything runs on the VM.
- With `gemma3:4b` the paper's local-model speed reproduces: 1.56 s (standard deviation, SD, 0.15) per sample
  against the paper's 1.48 s (SD 0.58).
- The instruct build shows that the 21.6 s came from thinking, not from the pipeline:
  1.92 s per sample, same verdict on every scene.
- Every request uses temperature 0 and JSON mode. The record does not measure their
  effect on its own; run 1 of `qwen3-vl:8b` had 0 unparseable replies, and its second
  run had one (scene 18, after 159 s).

### Negative and risks

- The paper's cloud system (GPT-4), which had the paper's highest persons detected (40),
  ARR (92 %) and CAR (94 %), has no counterpart here (listed as a limitation in
  `docs/PAPER_RESULTS.md`). ARR is the action recommendation rate and CAR the
  contextual analysis rate (ADR-0025).
- `gemma3:4b` missed 2 of 22 emergencies; its count error (0.34) is close to YOLO's
  (0.36), "consistent with it repeating the YOLO count it is given".
- Self-reported confidence is not calibrated (0.98 for the instruct build, 0.90 for
  `gemma3:4b`).
- `analyse.py` and `llm_check --vision` call the `openai` client directly, not the
  provider interface of ADR-0015, so the experiment is tied to an OpenAI-compatible
  server.
- Ollama model tags can change behind the same name; `OLLAMA_TAG` defaults to `latest`.

### Follow-ups

- `.env.example` says to pin the Ollama image once a version works; not done yet.
- Plan B after 2026-11-30 lists "LLM called only on events" and "verify before acting"
  as improvements to measure; not started.

## Verification

- `llm_check` and `llm_check --vision` passed with `qwen3-vl:8b` on the VM (warm image
  answer 0.6-1.3 s; the first 27 s while loading) (`docs/PAPER_REPRODUCTION.md`).
- Measured on the same 44 frames (`docs/PAPER_RESULTS.md`):

  | | `gemma3:4b` | `qwen3-vl:8b-instruct` | `qwen3-vl:8b` |
  |---|---|---|---|
  | time per sample, mean (SD) | 1.56 s (0.15) | 1.92 s (0.20) | 21.6 s (10.1) |
  | completion tokens, mean | 129 | 94 | 2,139 |
  | situation correct | 42/44 | 44/44 | 44/44 |

- `src/agentic_uav/test/test_analyse.py`: `test_parse_reply_variants`,
  `test_normalise_types`, `test_prompt_lists_actions_and_has_no_ground_truth`,
  `test_capture_frames_and_resume` (result file names, including `_nothink`). The
  `--no-think` guard itself has no unit test.

## History

- 2026-11-23 (`8f40761`): local only; `qwen3-vl:8b` replaces `qwen3:14b` as default;
  `llm_check --vision`. The plan already lists `gemma3:4b` as an "optional extra local
  tier".
- 2026-11-23 (`1f2cfc3`): `--no-think` option (`reasoning_effort: "none"`).
- 2026-11-24 (`5af8747`): guard stops `--no-think` runs whose model still thinks.
- 2026-11-30 (`48938b3`, `25cc155`): `gemma3:4b` and `qwen3-vl:8b-instruct` added and
  measured.
