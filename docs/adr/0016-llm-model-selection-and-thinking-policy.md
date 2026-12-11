# ADR-0016: Run one local tool-calling model sized for the shared 16 GB GPU (now `qwen3-vl:8b`), keep thinking on for missions, and gate every model with `llm_check`

- **Status:** Accepted, amended 2026-11-16 (thinking turned off after run 1, then back on after run 2) and 2026-11-23 (`qwen3-vl:8b` replaces `qwen3:14b` as the single model)
- **Date:** 2026-11-15
- **Related:** ADR-0006 (the GPU VM and its 16 GB of VRAM), ADR-0007 (Gazebo also renders on this GPU), ADR-0011 (heading error behind run 3's false positive), ADR-0014 (YOLO also uses this GPU), ADR-0015 (the adapter that serves the model), ADR-0017 (missions whose behaviour drove the thinking policy), ADR-0018 (the 16k context budget), ADR-0022 / ADR-0024 (the reproduction needs a local vision model)
- **Evidence:** `3269e40`, `dde7834`, `926c94b`, `53fd452`, `dac9bcf`, `8f40761`, `1f2cfc3`, `5af8747`, `25cc155`; `compose.yaml` (`llm` service), `.env.example`, `src/agentic_uav_bringup/config/params.yaml` (`reasoning_node`), `src/agentic_uav/agentic_uav/reasoning/llm_check.py`, `reasoning/reasoning_node.py`, `docs/REBUILD_PLAN.md`, `docs/PAPER_REPRODUCTION.md`, `docs/PAPER_RESULTS.md`, `docs/RUN_GUIDE.md` section 7

## Context

One NVIDIA RTX 5070 Ti graphics processing unit (GPU) with 16 GB of video memory (VRAM) serves three users: Gazebo
rendering (~1-2 GB, RUN_GUIDE), YOLO (the object detector) and the large language model
(LLM). The model must support native tool calling in Ollama, because the agent acts only
through tools (ADR-0017). Model weights plus the key-value (KV) cache, the memory that
holds the context, must leave room for the rest.

Many open models, including Qwen3, can "think": they write hidden reasoning before
answering. Thinking costs time. Measured on the VM (`docs/REBUILD_PLAN.md`):

- **Phase 3 run 1** (`qwen3:14b`, thinking on): 25-40 s per step. The vehicle flew
  takeoff -> scan -> move -> scan -> survivor and ended 0.44 m above it. It reported
  failure because of a scan-tool bug.
- **Phase 3 run 2** (thinking off, ~2 s per step): "no plan". It reached the survivor
  5 times (0.2-0.5 m) without finishing, flew to the landing pad ~15 times, and ran out
  of its 40 steps.
- **Phase 3 run 3** (thinking on): takeoff -> scan -> navigate_to -> finish in 4 steps.

The paper reproduction (branch `paper-sim`, from 2026-11-23) also needs the model to read
camera images. `qwen3:14b` reads text only, and the GPU cannot hold it plus a separate
vision model next to Gazebo and YOLO (`docs/PAPER_REPRODUCTION.md`).

## Decision

1. **One model at a time, chosen by VRAM.** RUN_GUIDE section 7 rule: weights + KV cache
   must leave ~2 GB for Gazebo, so "~14B at 4-bit, or ~8B at 8-bit". `LLM_MODEL` in
   `.env` names the model, and both the `llm` service and `reasoning_node` use it.
   - 2026-11-15: `qwen3:14b` (4-bit), text and tools.
   - 2026-11-23: `qwen3-vl:8b` (vision + tools + thinking, ~6 GB at 4-bit) as the single
     model for both image analysis and flight tools. Named fallbacks: `qwen2.5vl:7b`,
     and `gemma3:12b` (vision, but no tool calling). `qwen3:14b` stays documented as the
     text-only alternative in `.env.example`.
2. **Context and cache:** `LLM_CONTEXT=16384` (passed as `OLLAMA_CONTEXT_LENGTH`),
   `OLLAMA_KV_CACHE_TYPE: q8_0` (8-bit KV cache) and `OLLAMA_FLASH_ATTENTION: "1"`. The
   record does not state why flash attention is on.
3. **Thinking on for missions.** `llm.reasoning_effort: ""` sends nothing, so the model
   default applies (Qwen3: thinking on). The `params.yaml` comment records the evidence:
   "Off, qwen3:14b answered in ~2 s but planned nothing (reached the survivor 5 times
   without finishing); on, 25-40 s per step." Thinking text is kept for the trace but not
   sent back to the model (ADR-0018). `llm.timeout_s: 180`; its `params.yaml` comment
   says a local 14B model "answers in a few seconds; the first request also loads it
   into VRAM". `llm.temperature: -1` means the server default.
4. **Preload and keep loaded.** The `llm` service pulls the model, then runs one
   "Reply with OK." prompt so the model sits in GPU memory before the first mission.
   It is "healthy" only when `ollama ps` lists the model. `OLLAMA_KEEP_ALIVE: "-1"`
   keeps it in VRAM between missions "instead of unloading after 5 min". The health
   check polls every 10 s until healthy, then every 5 min, because each check logs
   two lines.
5. **Gate with `llm_check`** (`python3 -m agentic_uav.reasoning.llm_check`, inside the
   agent container). The tool check sends one `takeoff` tool and "Take off to 5 metres."
   and needs `takeoff(altitude=5)`. `--vision` sends a generated image of a filled circle
   in a random colour (red, green or blue) and needs that one colour named. A new model
   "must pass `llm_check` and `llm_check --vision` on the VM before it is adopted"
   (`docs/PAPER_REPRODUCTION.md`).

## Alternatives considered

- **Gemini models in the cloud.** Replaced by a local model because of free-tier
  limits (see ADR-0015).
- **Thinking off (`llm.reasoning_effort: none`)**, tried in `53fd452` after run 1 to cut
  25-40 s steps to ~2 s. Reverted in `dac9bcf` because run 2 had no plan.
- **`qwen3:14b` as the mission model.** Used up to Phase 3. Replaced on 2026-11-23
  because it cannot read images, and a second vision model would not fit.
- **`qwen2.5vl:7b`, `gemma3:12b`.** Listed as fallbacks only, not run as mission models.
- **Analysis-only models** (`gemma3:4b`, `qwen3-vl:8b-instruct`, 2026-11-30) were run
  for the offline image analysis (ADR-0023, ADR-0024), not as mission models.
- **Not evaluated:** larger contexts than 16k, and 8-bit weights for the 8B model.

## Consequences

### Positive

- One model fits next to Gazebo and YOLO. `qwen3:14b` measured ~10.6 GB with 16k
  context and q8 KV, fully on the GPU (41/41 layers).
- With thinking on, run 3 planned the mission in 4 steps with prompts ≤ 2.0k tokens.
  (Its success was a false positive caused by a perception heading error, not by the
  model; see ADR-0011.)
- Preloading removes the cold start from the first mission (first load ~150 s for
  `qwen3:14b`; 27 s for the first `qwen3-vl:8b` image answer).
- `llm_check` gives a quick pass/fail answer for a new model without ROS or the
  simulator.

### Negative and risks

- **Thinking is slow:** 25-40 s per mission step with `qwen3:14b`. In the image analysis,
  `qwen3-vl:8b` thinking averaged 21.6 s per sample against 1.92 s for the instruct
  build, with the same verdicts on these scenes (`docs/PAPER_RESULTS.md`).
- **`qwen3-vl:8b` cannot turn thinking off.** `--no-think` (`reasoning_effort: none`) still
  produced ~8.8k characters of thinking (`docs/PAPER_REPRODUCTION.md`). For this model,
  `llm.reasoning_effort` is not a real switch.
- **No mission has been recorded with `qwen3-vl:8b`.** The run 2 evidence came from
  `qwen3:14b`. Only `llm_check` (one tool call) has been checked with the current
  default.
- The `llm` health check does not gate the agent (`agent` `depends_on: [sim]` only).
  An early mission can still hit a model that is loading.
- The vision check picks one of three colours, so a model that always names the same
  colour passes one run in three. Repeat it for confidence.
- Docs are out of step: `docs/RUN_GUIDE.md` section 0 still calls `qwen3:14b` the
  default (sections 3 and 7 use it in examples), while `.env.example`, `compose.yaml`
  and `params.yaml` say `qwen3-vl:8b`.

### Follow-ups

- Run the ~10-mission series (`docs/REBUILD_PLAN.md` "Next") with the current model,
  and record success rate and step time.
- Decide whether missions should use a thinking or an instruct build, measured on
  missions rather than on still images.
- Update RUN_GUIDE to the current default model.
- Pin `OLLAMA_TAG`.

## Verification

- VM, 2026-11-16: `qwen3:14b` 41/41 layers on the GPU, ~10.6 GB, `llm_check` PASS at
  1.9 s warm (`docs/REBUILD_PLAN.md`).
- Thinking evidence: Phase 3 runs 1-3 as above (`docs/REBUILD_PLAN.md`; commits `53fd452`,
  `dac9bcf`).
- `qwen3-vl:8b` passed tools and vision on the VM; warm image answers 0.6-1.3 s
  (`docs/PAPER_REPRODUCTION.md` status).
- Mission success with `qwen3-vl:8b`: not yet verified.

## History

- 2026-11-15 (`3269e40`): `llm` service with `qwen3:14b`, 16k context, q8 KV cache,
  keep-alive -1.
- 2026-11-16 (`926c94b`, `dde7834`): health check timing, then preload with a "healthy when
  loaded" check.
- 2026-11-16 (`53fd452`): thinking off after run 1. Reverted the same day (`dac9bcf`) after
  run 2.
- 2026-11-23 (`8f40761`): `qwen3-vl:8b` default; `llm_check --vision` added.
- 2026-11-23/24 (`1f2cfc3`, `5af8747`): analyser `--no-think`; runs that still think are
  stopped.
- 2026-11-30 (`25cc155`): `gemma3:4b` and `qwen3-vl:8b-instruct` results for analysis only.
