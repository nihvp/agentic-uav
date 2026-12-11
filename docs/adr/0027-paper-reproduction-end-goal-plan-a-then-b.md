# ADR-0027: Make reproducing Koubaa & Gabr the end goal, and since the 2026-11-30 supervisor meeting match the paper's simulation first (Plan A), then add measured improvements (Plan B)

- **Status:** Accepted, amended 2026-11-30 (Plan A then Plan B, after the supervisor meeting). Partly implemented: A1 done; A2 built but no Hajj capture recorded; the other Plan A items and all of Plan B not started.
- **Date:** 2026-11-23
- **Related:** ADR-0002 (the phase gate this change of direction skipped), ADR-0003 (the layers the reproduction reuses; Phase 3-6 status), ADR-0022 (scene set), ADR-0023 (capture and offline analysis), ADR-0024 (step A1: faster local models), ADR-0025 (scoring with the paper's metrics), ADR-0026 (step A2: Hajj-style world), ADR-0019 (the MCP alert tool the email alert would need), ADR-0016 (the default model changed for the paper), ADR-0028 (how results reach the repository)
- **Evidence:** commits `e345770`, `8f40761`, `9aa0eb1`, `9dba7c5`, `48938b3`, `c941abc`, `25cc155`, `727144a`; branch heads `rebuild` = `a0162ed`, `paper-sim` = `925ecc4`; files `docs/REBUILD_PLAN.md` (sections "Status (2026-11-16)" and "Paper reproduction (branch `paper-sim`)"), `docs/PAPER_REPRODUCTION.md` (opening paragraph, "Our setup and differences", "Closer to the paper (after the 2026-11-30 supervisor meeting)", "Status"), `docs/PAPER_RESULTS.md`, `README.md`, `compose.yaml`, `src/agentic_uav/agentic_uav/integration/mcp_server.py`, `src/agentic_uav/test/test_hajj_assets.py`

## Context

The rebuild (ADR-0002) was planned as phases. Each phase ends with an acceptance
check, and `docs/REBUILD_PLAN.md` says: "Do not start a phase until the previous one
passes." Phase 3 (reasoning) is accepted when "Find the survivor and hover above them"
completes. Phases 4 (MCP, Model Context Protocol), 5 (learning) and 6 (evaluation)
follow.

On 2026-11-22 the last commit on branch `rebuild` (`a0162ed`) verified the heading fix
and a Phase 2 re-check. Phase 3 run 3 had reported success, but with a false positive
(survivor placed 4.5 m off). The plan's open item was: "Next: repeat the mission ~10
times and record the success rate". That item is still open in the current
`docs/REBUILD_PLAN.md`.

Commit `8f40761` (2026-11-23, 00:03) started a new branch, `paper-sim`, and added
to `docs/REBUILD_PLAN.md`: "The end goal: reproduce the experiment of Koubaa & Gabr,
'Agentic UAVs' (arXiv 2509.13352v2)" (UAV: unmanned aerial vehicle, a drone). The paper's Section 4 compares a rule-based YOLO
(an object detector) system with LLM (large language model) "agentic" systems on 44
samples per system, taken from simulated crowd scenes (ADR-0022, ADR-0025). The
repository does not state why the goal changed.

By 2026-11-24 the first reproduction was complete and written up in
`docs/PAPER_RESULTS.md` (`9dba7c5`): generic Gazebo person models, offline analysis of
saved frames, `qwen3-vl:8b` at 21.6 s per sample against the paper's 1.48 s for its
local model, and perfect accuracy on "easy scenes" (`docs/PAPER_REPRODUCTION.md` calls
this a "ceiling effect"). Then a supervisor meeting took place on 2026-11-30 (section
title in `docs/PAPER_REPRODUCTION.md`). The repository records the plan agreed there,
not the discussion or how the first reproduction was judged.

## Decision

1. **The end goal is the paper's experiment.** Run Section 4 in this stack and "report
   our own results with the same metrics" (`docs/PAPER_REPRODUCTION.md`). The work lives
   on branch `paper-sim`. It started before Phase 3 was accepted. Phase 3 acceptance and
   Phases 4-6 are deferred, not removed: they are still listed in `docs/REBUILD_PLAN.md`.
2. **The paper's numbers are "the reference, not a target to hit"**, because "some are
   inconsistent". `docs/PAPER_RESULTS.md` prints the paper's values in brackets next to
   ours and lists "Notes on the paper" (for example YOLO at 29.5 us per sample, and
   "105 times slower" in the text against ~50,000x and 168,000x in Table 2).
3. **Every difference from the paper is listed and reported.** The table "Our setup and
   differences" lists six rows: ROS 2 (Robot Operating System 2) Jazzy and PX4 (the
   flight-control software) 1.16.0 instead of Humble and 1.14.3; the camera; YOLOv11
   (same); local models only; the person models; the email alert. Two rows are marked
   "report it" (the ROS 2 / PX4 versions and the person models).
   `docs/PAPER_RESULTS.md` repeats the differences in "What we ran" and "Limitations".
4. **The reproduction reuses the stack's layers.** Capture flies through the action
   layer (ADR-0023). The ground rule of ADR-0002 still applies: no system under test
   reads the ground truth.
5. **After 2026-11-30, Plan A comes first, then Plan B.** In the words of the plan:
   "(A) make the simulation the paper's ... (B) then add measured improvements over it".

| Plan A item | Status on `paper-sim` (`925ecc4`) |
|---|---|
| A1. Faster models on the existing captures (`gemma3:4b`, `qwen3-vl:8b-instruct`) | Done: `48938b3`, results in `25cc155` (ADR-0024) |
| A2. Desert world and white-clad pilgrims (`hajj_sar`, `ihram_person`) | Built (`c941abc`, `727144a`); no Hajj capture or result recorded (ADR-0026) |
| Live patrol with tracked IDs (identities) | Not started: no code |
| Detection Report page | Not started: no code |
| Executed land-and-deploy plus email alert | Not started. The MCP tool `emergency_alert_dispatch` is a mock ("Nothing is actually sent"); the "local mail sink" in the differences table does not exist in `compose.yaml`; "Response demo" is unchecked in "Status" |

A1 is not in the plan's parenthesised list of Plan A items; the document numbers it A1
under the same heading.

| Plan B item (improvement to measure) | Status |
|---|---|
| LLM called only on events | Not started |
| Evidence over several frames | Not started (only `rgb_0.png` is analysed, ADR-0023) |
| Verify before acting | Not started |
| Harder scenes | Not started (also "Next steps" item 1 in `docs/PAPER_RESULTS.md`) |

The plan names each item in one phrase only. The repository does not define them
further (for example which tracker gives the IDs, or what the report page shows).

The record does not state why A comes before B. Likely reason (inferred): B is defined
as improvements "over it", so each one is measured against a simulation that already
matches the paper.

## Alternatives considered

- **Finish the phase-gated rebuild first** (Phase 3 acceptance, then Phases 4-6). Not
  followed. The record does not state the reason. ADR-0002 notes the skipped gate but
  does not decide it; this ADR records it as a decision.
- **Treat the paper's numbers as targets.** Rejected in the first plan (`8f40761`):
  they are a reference, partly inconsistent.
- **Stop at the first reproduction** (grey world, generic people, one thinking model).
  Not followed: the 2026-11-30 plan adds Plan A and Plan B on top of it. The record does
  not state the reason.
- **A cloud GPT-4 tier, as in the paper.** Not run; a recorded difference (ADR-0024).
- Not evaluated: doing Plan B before Plan A, or both together. The record shows only
  the A-then-B order.

## Consequences

### Positive

- The project has a concrete, measurable target: n = 44, the paper's metrics and tests.
  First results came on 2026-11-23 (`9aa0eb1`), the day the branch started.
- With A1 the paper's local-model speed reproduces: `gemma3:4b` 1.56 s per sample
  against the paper's 1.48 s.
- Differences and the paper's own inconsistencies are written down, so the results can
  be read honestly. Correctness against the ground truth is added (ADR-0025).
- The reproduction exercised real layers: the action layer for capture, and a YOLO
  detector added to perception (`detector: color+yolo` default, `8f40761`).

### Negative and risks

- Phase 3 was never accepted, and the Phase 4-6 work has not been done. Skeleton parts
  exist (the MCP server and the vector store date from `e345770`), but MCP is not wired
  into reasoning (ADR-0019), the after-action write-back is missing (ADR-0020), and
  there is no scenario runner or CI (continuous integration).
- The paper work changed shared defaults in `8f40761`: the default LLM for the mission
  stack went from `qwen3:14b` to `qwen3-vl:8b` (`params.yaml`, `compose.yaml`,
  `.env.example`, `reasoning_node.py`), and the perception detector in `params.yaml`
  from `color` to `color+yolo`. The Phase 3 runs in `docs/REBUILD_PLAN.md` predate this; the record
  shows no mission run since.
- `README.md` still says "Status: rebuild in progress" and does not mention the paper.
  `paper-sim` is not merged into `rebuild` or `main`; `main`, the remote's default
  branch, holds only `8786d3f` and `96520f2`.
- "Reference, not target" gives no pass or fail line. Plan A and Plan B have no
  acceptance checks, unlike the phases.
- Three of the five Plan A items have no code yet. Under the A-then-B order, Plan B
  waits for them.

### Follow-ups

- A2: the VM (virtual machine) steps in `docs/PAPER_REPRODUCTION.md` (generate
  `ihram_person`, switch to `PX4_GZ_WORLD=hajj_sar`, spawn scene 1, capture it into
  `captures_hajj`). The document gives no steps yet for capturing all 44 Hajj scenes,
  analysing them or scoring them.
- Remaining Plan A: live patrol with tracked IDs, Detection Report page, executed
  land-and-deploy plus email alert ("Respond (next)", pipeline step 5).
- Plan B, each item measured against Plan A.
- The record does not say whether Phase 3 acceptance and Phases 4-6 will resume.
- Update `README.md` to name the current goal.

## Verification

- End goal, run 1 (2026-11-23): rule vs `qwen3-vl:8b`, 44 samples each, all differences
  in time, confidence, ARR (action recommendation rate), CAR (contextual analysis rate)
  and correct response significant at p < 0.001 ("First results" in
  `docs/PAPER_REPRODUCTION.md`; summarised in `docs/PAPER_RESULTS.md`).
- A1 (2026-11-30): `gemma3:4b` 1.56 s (SD, standard deviation, 0.15),
  `qwen3-vl:8b-instruct` 1.92 s (0.20), measured on the same 44 frames.
- A2: six unit tests in `src/agentic_uav/test/test_hajj_assets.py` (asset rewriting,
  recolouring, the spawner choosing `ihram_person` only in the Hajj world). No run of
  the Hajj world in the simulator is recorded.
- The other Plan A items and all of Plan B: not yet verified (not started).

## History

- 2026-11-22: last commit on `rebuild` (`a0162ed`); Phase 3 "Next" item open.
- 2026-11-23 (`8f40761`): `paper-sim` starts; end goal, "reference, not a target",
  differences table. First results the same day (`9aa0eb1`).
- 2026-11-24 (`9dba7c5`): `docs/PAPER_RESULTS.md` with paper values in brackets,
  limitations and notes on the paper.
- 2026-11-30: A1 script (`48938b3`); the "Closer to the paper" section with Plan A/B
  and A2 (`c941abc`); A1 results (`25cc155`); A2 person fix (`727144a`).
