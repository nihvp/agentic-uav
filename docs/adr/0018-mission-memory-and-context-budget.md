# ADR-0018: Keep a mission sighting log (`known_objects`, `above`) and compact the history so every mission fits the LLM context

- **Status:** Accepted, amended 2026-11-22 (context budget: compaction, goal in the system prompt, prompt-size logging; overflow then ruled out as the cause of run 2)
- **Date:** 2026-11-16
- **Related:** ADR-0011 (heading error that put a wrong position into the log in run 3), ADR-0013 (the scene graph the log is built from), ADR-0015 (`usage` and `thinking` fields), ADR-0016 (16k context, thinking on), ADR-0017 (the loop and tools that carry this memory), ADR-0020 (the learning layer: long-term memory across missions, separate from this)
- **Evidence:** `dac9bcf`, `e5d4cd8`, `ff2f6eb`, `62022d9`; `src/agentic_uav/agentic_uav/reasoning/sightings.py`, `reasoning/history.py`, `reasoning/agent_loop.py`, `reasoning/reasoning_node.py`, `reasoning/prompts.py`, `compose.yaml` (`LLM_CONTEXT`), `src/agentic_uav_bringup/config/params.yaml` (`llm.context_tokens`), `docs/REBUILD_PLAN.md`, `docs/RUN_GUIDE.md` section 6

## Context

Two problems showed up in the Phase 3 missions on the VM.

**The model lost track of objects.** The perception scene graph "forgets an object a few
seconds after it leaves the camera view (and gives it a new id when it comes back)"
(`sightings.py`). The camera is pitched 45° down and cannot see straight below, so a
target disappears just as the vehicle arrives above it. In run 2 (`qwen3:14b`, thinking
off) the model reached the survivor 5 times (0.2-0.5 m) without finishing, flew to the
landing pad ~15 times, and used all 40 steps (`docs/REBUILD_PLAN.md`).

**The history could outgrow the context.** The model's context window (the most text it
can read at once) is `LLM_CONTEXT=16384` tokens. Commit `e5d4cd8` notes that this window
must hold the system prompt, the tool schemas (9 tools in `reasoning_node.py` plus
`finish_mission`, counted from the code) and up to 40 steps, and each step's result
repeats `scene` and `known_objects`. When the prompt overflows, Ollama silently drops
the oldest messages, and the oldest message is the mission goal. The commit called this
"a likely cause of Phase 3 run 2 flying without a plan".

The v0 prototype had no mission memory: each prompt held the current scene and the last
observation only (`archive/v0`, `react_engine.py`; a `history` list was declared but not
used).

## Decision

1. **Mission sighting log** (`SightingLog`, `sightings.py`, reset at the start of each
   mission). It records only nodes marked confirmed. A new sighting merges with an
   existing one when the label matches and the horizontal distance is under 2.5 m
   (4.0 m for `landing_zone`, which is placed up to ~3 m apart from different
   viewpoints). Merged positions are a running average with `times_seen`, under a stable
   reference such as `survivor-1`. It only holds what perception reported and never reads
   simulator state.
2. **Tool results carry the log.** `takeoff`, `navigate_to` and `scan` results include
   `known_objects`. `navigate_to` also includes `above`: known objects within 1.5 m
   horizontally of the arrival point. The system prompt says to plan from
   `known_objects`, and that if the target is listed in `above`, "the goal is achieved".
3. **History compaction** (`history.py`, called before every LLM request):
   - only the newest `known_objects` is kept; older copies become
     `"(superseded by a later known_objects)"`;
   - `scene` and scan `objects` older than 2 steps (`keep_full_steps=2`) become
     `"(omitted from older results to save context)"`;
   - only the copy sent to the model is changed; the saved trace keeps every result.
4. **Goal repeated in the system prompt** (`Mission goal: ...` appended), as well as in
   the first user message, so it survives if the server drops old messages.
5. **Thinking text is not replayed.** `LLMResponse.thinking` goes to the trace only.
6. **Prompt-size logging.** Each step logs the server's `prompt_tokens` and an estimate
   (~3.5 characters per token). It warns when the larger of the two reaches 85 %
   (`CONTEXT_WARN_FRACTION`) of `llm.context_tokens` (`-1` = read `LLM_CONTEXT`). The
   trace `stats` record the largest prompt.

## Alternatives considered

- **Let the model recall positions from the raw history.** This is what happened
  before the log existed: run 2 flew back and forth without finishing.
- **v0's single last observation, no memory.** Not carried over.
- **Raise `LLM_CONTEXT`.** The warning message suggests it as a remedy, but a larger
  context costs VRAM shared with Gazebo and YOLO (RUN_GUIDE section 7). Not chosen as the
  default.
- **"Context overflow caused run 2."** Proposed in `e5d4cd8` and ruled out in `ff2f6eb` (see
  Verification). The safeguards were kept anyway.
- **Not evaluated:** summarising old history with the model, and using the learning
  layer's vector store for in-mission memory.

## Consequences

### Positive

- Objects stay known after they leave the camera view, and the vehicle can tell it
  has arrived above a target the camera can no longer see.
- Prompts stay small. Run 3 finished in 4 steps with prompts ≤ 2.0k tokens.
- The trace keeps everything, so compaction loses nothing for later review.
- Overflow is now visible in the logs (warning, `stats`) instead of silent.

### Negative and risks

- **The log trusts perception.** In run 3 perception placed the survivor 4.5 m off
  because of a PX4 heading error (ADR-0011), and the mission reported a false success.
  The log stores whatever perception reports, so it cannot catch such an error.
  (Inferred: the record does not show the run 3 trace, so it does not say whether the
  model read the wrong position from `objects` or from `known_objects`.)
- Merging uses label and distance only. Two objects of the same label within 2.5 m
  would merge into one.
- `above` uses horizontal distance only, and its 1.5 m radius is a fixed value.
- The 3.5 characters-per-token estimate is rough. The warning only logs; nothing is
  done automatically.
- Compaction only handles tool results that are JSON objects. Other results stay as
  they are.

### Follow-ups

- Watch the largest prompt in the ~10-mission series (`docs/REBUILD_PLAN.md` "Next").
- Re-check the budget if tools or the model change (the `qwen3-vl:8b` default has no
  recorded mission yet).

## Verification

- Unit tests: `src/agentic_uav/test/test_sightings.py` (repeat sightings merge and
  average; the landing pad seen from four sides is one object; unconfirmed nodes are
  ignored; `near` reports what the vehicle is above),
  `src/agentic_uav/test/test_history.py` (old snapshots and superseded `known_objects`
  replaced, newest kept, compaction is idempotent, the estimate grows with history),
  `src/agentic_uav/test/test_agent_loop.py` (goal in the system prompt, thinking kept out
  of history, history compacted but not the trace, usage stats and the context warning).
  These tests were not re-run while writing this ADR.
- **Truncation check** (`docs/REBUILD_PLAN.md`, `ff2f6eb`, 2026-11-22): Ollama's log
  (`docker compose logs llm | grep -i truncat`) shows `truncated = 0` for every request
  of runs 1 and 2. Run 2's prompt grew ~200 tokens per step to 7.9k at step 40, half of
  the 16k context. Run 2 "failed on planning (thinking off), not lost history".
- Run 3 (after the sighting log and compaction): 4 steps, prompt ≤ 2.0k tokens.
- Whether the sighting log alone fixes run 2's aimless flying: not yet verified. Thinking
  was turned back on at the same time (`dac9bcf`), so the two effects are not separated.

## History

- 2026-11-16 (`dac9bcf`): `SightingLog`, `known_objects` and `above` in tool results; prompt
  rules to plan from them.
- 2026-11-22 (`e5d4cd8`): history compaction, goal in the system prompt, thinking out of
  history, prompt-size logging and the 85 % warning.
- 2026-11-22 (`ff2f6eb`): overflow ruled out for run 2; safeguards kept.
