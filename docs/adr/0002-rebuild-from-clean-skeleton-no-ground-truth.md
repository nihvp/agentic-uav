# ADR-0002: Rebuild from a clean skeleton, archive the v0 prototype, and forbid any layer from reading simulator ground truth or faking an outcome

- **Status:** Accepted
- **Date:** 2026-11-03
- **Related:** ADR-0001 (how this record is kept), ADR-0003 (the five layers the rebuild keeps), ADR-0004 (the new simulation stack), ADR-0009 (one owner of PX4 control replaces the v0 relay), ADR-0013 (sensor-only perception), ADR-0019 (real MCP server replaces canned responses), ADR-0021 (unit tests without fallbacks), ADR-0022, ADR-0023 and ADR-0025 (how the paper reproduction keeps ground truth out of the agent and the analysers)
- **Evidence:** `8786d3f`, `c67057b` (branch `archive/v0`), `e345770`, `524ee48`, `c81d557`, `8f40761`, `56b1a0b`, `6e941a8`, `98baa52`; `docs/REBUILD_PLAN.md` (opening paragraph, "Key differences from v0", "What was salvaged from v0"), `docs/PAPER_REPRODUCTION.md` (Pipeline), `src/agentic_uav/agentic_uav/experiment/capture_io.py`, `src/agentic_uav/agentic_uav/experiment/analyse.py`

## Context

The first version of the project (v0) was committed on 2026-11-01 (`8786d3f`, "Setup
files for 5 layer architectureand ROS", typo as in the commit). It used ROS 2 (Robot Operating System 2)
Humble, Gazebo Harmonic, PX4 SITL (software-in-the-loop autopilot), the Gemini API
and an MCP (Model Context Protocol) layer. Reading branch `archive/v0` shows that much
of its apparent success did not come from the agent:

- **Perception read the simulator's truth.** `GazeboWorldMonitor` in
  `perception/perception_node.py` polled Gazebo (`gz topic ... /pose/info`, then
  `gz model --list` as a fallback) for every model's true position. It labelled
  models by name and injected them into the scene graph through
  `SceneGraphBuilder.update_world_entity`. It also replaced the drone's pose with
  Gazebo's true pose when odometry went silent.
- **A second controller and a faked rescue.** `src/ros_to_gz_relay.py` sent velocity
  commands straight to Gazebo (`/model/agentic_uav/cmd_vel`) next to the action node.
  When a waypoint came near a survivor, it "evacuated" the survivor by teleporting the
  model to the landing pad with Gazebo's `set_pose` service and logged
  "RESCUE SUCCESS". A hard-coded fallback picked `survivor_target` for any waypoint
  with x > 6 and y > 2.
- **A fake drone.** The world `search_and_rescue_harmonic.sdf` contained its own
  `agentic_uav` model moved by Gazebo's VelocityControl plugin, not a PX4 vehicle.
- **Canned reasoning and tools.** `GeminiClient` fell back to a regex "offline
  planner" (`_generate_simulated_react`) when there was no API key or the call failed.
  `mcp_server_registry.py` returned canned responses. `YOLODetector` switched to a
  "synthetic perception engine" when the model was missing.
- **Non-deterministic memory.** The fallback embedder in `learning/vector_store.py`
  used Python's `hash()`, which changes between processes.

The v0 tests (`tests/test_agentic_uav.py`, 7 tests) relied on these fallbacks:
for example `test_reasoning_react_engine` set an empty API key to trigger the
offline planner, and `test_perception_yolo_synthetic_fallback` exercised the synthetic
detector. A demo could therefore look like a successful mission while no
layer had done the work.

## Decision

1. **Archive v0.** Branch `archive/v0` keeps the prototype as it was, including the
   uncommitted interface package split, debug scripts and relay (`c67057b`,
   2026-11-03).
2. **Start from a clean skeleton** on a new branch `rebuild` (`e345770`, 2026-11-03):
   ROS 2 Jazzy, PX4 SITL with the `gz_x500_depth` airframe, Gazebo Harmonic, Docker
   Compose (ADR-0004, ADR-0005), with a phased plan in `docs/REBUILD_PLAN.md`. Each
   phase ends with a demo and an acceptance check, and the plan says not to start a
   phase until the previous one passes.
3. **Ground rule for every phase:** "no layer may read simulator ground truth or fake
   an outcome." Anything not implemented "fails loudly or reports 'not available' to
   the reasoning layer; it never returns canned success." In practice:
   - Only `action_node` sends PX4 setpoints; no relay, no direct `gz` velocity
     commands, no CLI subprocesses (ADR-0009).
   - Every LLM tool is a ROS action or service whose real response becomes the
     observation.
   - Perception uses camera, depth and PX4 odometry only; no `gz model` polling and
     no labelling by model name (ADR-0013).
   - No hard-coded world coordinates outside the world SDF (Simulation Description
     Format) file.
4. **Salvage only what passes the rule:**

| v0 file | In the rebuild |
|---|---|
| `perception/scene_graph_builder.py` | Kept; `update_world_entity` (ground-truth injection) removed |
| `learning/default_sop_knowledge.py` | Renamed `learning/sop_documents.py` |
| `agentic_uav_interfaces` msgs/srvs | Kept; `AgentCommand`, `TriggerReActCycle`, `ListMCPTools`, `ExecuteMCPTool` removed; `NavigateTo`, `FlightCommand`, `RunMission` added |
| `worlds/search_and_rescue_harmonic.sdf` | Now `search_and_rescue.sdf`: objects kept, fake drone removed, PX4 systems added |
| ReAct system prompt | Basis for `reasoning/prompts.py` |

   Deleted outright: `ros_to_gz_relay.py`, `GazeboWorldMonitor`, the regex offline
   planner, `mcp_server_registry.py`, `yolo_detector.py` with its synthetic mode,
   `react_engine.py`, `tool_actuators.py`, and the ad-hoc shell scripts under `src/`
   (`reset_survivor.sh`, `reload_relay.sh` and others).
5. **Where ground truth may be used.** Gazebo's true state may be read for diagnosis
   and one-off calibration, never at runtime by a layer (stated in
   `docs/REBUILD_PLAN.md` for Phase 2 and for the heading fix). In the paper
   reproduction, the scene file `experiments/paper/scenes.json` (the ground truth) is
   read by the spawner, the scorer and the figure script `scripts/paper_figures.sh`;
   the capture step reads only each scene's viewpoint and heading from it ("never the
   label or the people", `capture.py`).
   Gazebo's drone pose `eval_true_pose.txt`, written by `scripts/capture_scenes.sh`, is
   "for evaluation only; analysers must not read it" (`capture_io.py`). The analysers
   and the agent layers read neither file (ADR-0022, ADR-0023, ADR-0025).

## Alternatives considered

- **Fix v0 in place.** The record does not state why this was rejected. Likely reason
  (inferred): the ground-truth paths were in the core of perception, control and
  reasoning (relay, world monitor, offline planner), so removing them left little of
  the v0 runtime; the diff from `c67057b` to `e345770` deletes 3,923 lines and adds
  1,957.
- **Keep fallbacks so demos always run** (v0's synthetic YOLO, offline ReAct planner,
  canned MCP responses). Rejected by the ground rule: a missing part must fail or say
  "not available". The rebuild's `NullDetector` "detects nothing" rather than
  inventing detections, and `GeminiProvider` raises `GEMINI_API_KEY is not set.`
  instead of falling back.
- Not evaluated: deleting v0 without an archive branch. The record shows only the
  archive approach.

## Consequences

### Positive

- A mission result reflects what the layers actually did. Phase 3 run 3 shows the value:
  the agent reported success, but perception had placed the survivor 4.5 m from its SDF
  position. The cause was then diagnosed against Gazebo's true yaw, outside the agent
  ("diagnosis and one-off calibration only, never read at runtime",
  `docs/REBUILD_PLAN.md`). That led to the heading fix (ADR-0011).
- Failures are visible: the LLM sees errors such as "Learning layer rag_query service
  unavailable (memory is not running)." in `reasoning_node.py`.
- v0 remains readable for comparison on `archive/v0`.

### Negative and risks

- Honest components do less at first. Phase 2 used a colour-blob detector for
  solid-coloured stand-ins; debris (grey on grey) is not detected.
- The rule is enforced by review and by tests of specific parts, not by an automatic
  check. A future script could still query Gazebo at runtime.
- Work moved to the paper reproduction (branch `paper-sim`, started 2026-11-23 in
  `8f40761`) before Phase 3 acceptance: repeating the Phase 3 mission ~10 times is
  still listed as "Next" in `docs/REBUILD_PLAN.md`. The paper reproduction is not one
  of the numbered phases, so the record does not say whether this breaks the phase
  gate.

### Follow-ups

- Phase 3 acceptance: repeat "Find the survivor and hover above them" ~10 times and
  score by final position against the SDF, not the agent's success flag.
- Phase 4 (MCP client in the reasoning layer) and the after-action write-back of Phase 5
  are not implemented; the MCP server, the vector store and its services exist. Phase 6
  (scenario runner, CI) is not started (ADR-0003, ADR-0019, ADR-0020).

## Verification

- `test_analyse.py::test_prompt_lists_actions_and_has_no_ground_truth` checks that the
  analyser prompt carries detections but not their source.
- `test_perception.py::test_detection_without_depth_is_dropped` checks that the scene
  graph never guesses a position (hard-coded fallback depths were removed in `524ee48`).
- `test_vector_store.py::test_hashing_embedder_is_deterministic` replaces v0's
  `hash()` embedder.
- `test_experiment.py::test_model_list_failure_is_not_an_empty_world`: a failed Gazebo
  query raises instead of reading as an empty world.
- Not yet verified: no test or script scans the code for runtime use of Gazebo truth.

## History

- 2026-11-01: v0 committed (`8786d3f`).
- 2026-11-03: v0 archived (`c67057b`); clean skeleton and ground rule (`e345770`);
  Phase 2 removes the hard-coded fallback depths kept from v0 (`524ee48`).
- 2026-11-22: heading calibrated once against Gazebo's true yaw, written down as
  "diagnosis and one-off calibration only, never read at runtime" (`c81d557`).
- 2026-11-23: the paper reproduction keeps ground truth out of the agent: `scenes.json`
  is written for the spawner (`8f40761`); the capture step reads only the viewpoint and
  saves Gazebo's drone pose "for scoring only" (`56b1a0b`); the analysers read no
  ground truth (`6e941a8`); the scorer joins results with `scenes.json` (`98baa52`).
