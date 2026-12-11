# ADR-0021: Keep core logic in ROS-free Python modules so it runs under plain pytest, with ROS nodes as thin adapters

- **Status:** Accepted
- **Date:** 2026-11-03
- **Related:** ADR-0003 (the nodes that wrap this logic), ADR-0009 (`offboard.py`), ADR-0012 (`frames.py`), ADR-0013 (scene graph builder and camera model), ADR-0015 (LLM providers and `ScriptedProvider`), ADR-0017 (agent loop and `ToolRegistry`), ADR-0018 (`history.py`, `sightings.py`), ADR-0023 (`capture_io.py`), ADR-0025 (`score.py`), ADR-0002 (no fallbacks that make tests pass)
- **Evidence:** `e345770`, `524ee48`, `72bca1f`, `3269e40`, `53fd452`, `dac9bcf`, `e5d4cd8`, `8f40761`, `56b1a0b`, `9aa0eb1`, `6e941a8`, `98baa52`, `c941abc`, `727144a`; `src/agentic_uav/test/` (16 files), `src/agentic_uav/agentic_uav/action/offboard.py`, `src/agentic_uav/agentic_uav/reasoning/flight_waits.py`, `src/agentic_uav/agentic_uav/experiment/capture_io.py`, `src/agentic_uav/agentic_uav/reasoning/llm/scripted.py`, `README.md` (Tests), `docs/RUN_GUIDE.md` §11, `docs/REBUILD_PLAN.md` (Package layout, Phase 6)

## Context

ROS 2 (Robot Operating System 2) code needs a sourced ROS install, the generated
interface packages and, for PX4 (the autopilot), the `px4_msgs` package. In this
project those exist only inside the `agent` Docker container. The project owner edits
on a Mac and runs the stack on a remote VM (ADR-0006), so a test that needs ROS can
only run there, with the containers built.

Much of the important logic does not need ROS at all: the offboard flight state
machine, frame conversions, back-projection of detections into the map, the agent
loop, history trimming, and the paper reproduction's scoring. If that logic lived
inside the node classes, it could only be checked by running the stack in SITL
(software-in-the-loop simulation) on the VM.

v0 had a test file (`tests/test_agentic_uav.py`, 7 tests) that imported modules
directly, but several tests passed only because of fallbacks the rebuild removed
(ADR-0002): a synthetic YOLO mode and an offline ReAct planner triggered by an empty
API key.

## Decision

Core logic goes in plain Python modules that import no ROS package (`rclpy`,
`px4_msgs`, `agentic_uav_interfaces`, `sensor_msgs`, `cv_bridge`). The ROS nodes
(`*_node.py`, and `experiment/capture.py`) mainly subscribe, convert messages to plain
values (tuples, dicts, numpy arrays), call the core, and publish the result. The
exception is `reasoning_node.py`, which also holds the tool handlers (see Negative).

Techniques used to keep the core ROS-free:

- **Mirror constants instead of importing them.** `offboard.py` defines
  `CMD_DO_SET_MODE = 176`, `CMD_COMPONENT_ARM_DISARM = 400`, `CMD_NAV_LAND = 21`,
  `CMD_NAV_RETURN_TO_LAUNCH = 20`, `ARMING_STATE_ARMED = 2`,
  `NAV_STATE_OFFBOARD = 14` "so this module does not need px4_msgs".
- **Return what to publish.** `OffboardController.tick()` returns a `TickOutput`
  (stream flag, NED setpoint, yaw, vehicle commands); `action_node` turns it into
  messages. Timeouts are counted in ticks (`ControllerConfig` defaults
  `preroll_ticks = 10`, and `start_timeout_s * rate_hz` = 5.0 s x 20 Hz), so a test
  can step time exactly.
- **Inject time and data sources.** `flight_waits.wait_for()` takes a telemetry
  getter and `clock` and `sleep` arguments, "free of ROS so it can be unit tested with
  a fake clock".
- **Split a ROS script.** `experiment/capture.py` (ROS) keeps the flying; the steady-
  hover test and file layout are in `experiment/capture_io.py` ("ROS-free parts of the
  capture step").
- **Load heavy libraries lazily.** `YoloDetector` imports `ultralytics` on the first
  frame, so importing `detector.py` needs no torch.
- **A test-only LLM.** `ScriptedProvider` replays a fixed list of responses and raises
  when it runs out. It "never inspects the world" and is not a fallback. `make_provider`
  does not accept it (it raises `Unknown LLM provider` for any name other than
  `openai_compat`, `ollama`, `vllm` or `gemini`), so only `test_agent_loop.py`
  constructs it. Its docstring still says "Select it explicitly (llm.provider:
  scripted)", which `make_provider` would reject.

ROS-free modules today: `action/offboard.py`, `common/frames.py`,
`perception/{camera_model,detector,motion,scene_graph_builder}.py`,
`reasoning/{agent_loop,tools,flight_waits,scan,sightings,history,prompts,llm_check}.py`,
`reasoning/llm/*`, `learning/{vector_store,sop_documents}.py`,
`integration/mcp_server.py`,
`experiment/{scenes,spawn,capture_io,analyse,score,make_ihram_person}.py`. (Checked by
searching every module for imports of ROS packages: only the four `*_node.py` files
and `experiment/capture.py` have them.)

Tests live in `src/agentic_uav/test/` and run with
`cd src/agentic_uav && python3 -m pytest test -p no:cacheprovider`, on the Mac or the
VM, with no ROS and no simulator. They need `numpy`, `opencv-python-headless`,
`pytest` and `openai`. Tests that need optional packages skip without them
(`pytest.importorskip("google.genai")` in `test_gemini_pacing.py`,
`pytest.importorskip("scipy")` in two tests of `test_score.py`). Fakes stand in for
the outside world: `FakePX4` in `test_offboard.py`, `FakeClock` in
`test_flight_waits.py`, `FakeClient` for the OpenAI SDK in `test_openai_compat.py`.

## Alternatives considered

- **v0's approach:** plain pytest on modules that hid failures behind synthetic or
  offline fallbacks. Replaced in `e345770` because the fallbacks broke the ground rule
  (ADR-0002); the new tests check real behaviour, including failures
  (`test_tool_errors_become_observations`, `test_start_times_out_if_px4_refuses`).
- Not evaluated: ROS-level tests (`launch_testing`, tests that start nodes) or tests
  against a running simulator in CI. The record does not show them being considered.

## Consequences

### Positive

- Most logic can be checked on the Mac, without the VM, containers or simulator,
  before a push to the VM (`docs/RUN_GUIDE.md` §11: "Mac or VM, no simulator").
- Bugs found in SITL get a regression test at the pure-Python level. Examples:
  `test_merge_of_compacted_nodes_keeps_confirmed` (Phase 3 run 1 lost `confirmed`),
  `test_association_gate_grows_with_object_size` (the landing pad split into ~7
  tracks), `test_model_list_failure_is_not_an_empty_world` (scene 32 captured with
  the previous scene's people).
- The paper reproduction's scoring was tested on synthetic results before real data
  existed (`docs/PAPER_REPRODUCTION.md`, Status).

### Negative and risks

- The node files are not unit tested: `action_node.py` (245 lines),
  `perception_node.py` (163), `reasoning_node.py` (326, including every tool
  handler), `learning_node.py` (68) and `experiment/capture.py` (250). Their behaviour
  is checked only by SITL runs.
- Mirrored PX4 constants can drift from `px4_msgs` if the PX4 version changes; no test
  compares them.
- Fakes encode assumptions: `FakePX4` "moves the vehicle straight to the setpoint",
  which real PX4 does not.

### Follow-ups

- Phase 6 in `docs/REBUILD_PLAN.md`: run these unit tests in CI (continuous
  integration). There is no CI configuration in the repository yet.
- Not planned in the record: tests for the ROS node wrappers.

## Verification

- 85 test functions in 16 files at `727144a` (2026-11-30): `test_agent_loop.py` 8,
  `test_analyse.py` 5, `test_experiment.py` 13, `test_flight_waits.py` 5,
  `test_frames.py` 2, `test_gemini_pacing.py` 5, `test_hajj_assets.py` 6,
  `test_history.py` 5, `test_motion.py` 3, `test_offboard.py` 6,
  `test_openai_compat.py` 6, `test_perception.py` 8, `test_scan.py` 4,
  `test_score.py` 3, `test_sightings.py` 4, `test_vector_store.py` 2.
- No test file imports `rclpy`, `px4_msgs` or `agentic_uav_interfaces`.
- Pass/fail results are not recorded in the docs or commit messages, and the suite
  was not run while writing this ADR. Not yet verified by CI.

## History

- 2026-11-03: `e345770` introduces the pattern: 12 tests in 4 files (frames, offboard,
  agent loop, vector store). `524ee48` adds `camera_model.py` and perception tests (19).
  (Numbers in brackets are the count of `def test_` functions in
  `src/agentic_uav/test/` at that commit.)
- 2026-11-15: `72bca1f` adds `flight_waits.py`, `scan.py`, `motion.py` with tests
  (37); `3269e40` adds `OpenAICompatProvider` tests against a fake client (41).
- 2026-11-16 to 2026-11-22: regression tests for Phase 3 run 1 (`53fd452`, 44),
  `sightings.py` (`dac9bcf`, 48), `history.py` (`e5d4cd8`, 58).
- 2026-11-23: paper reproduction modules: `scenes.py` and `spawn.py` (`8f40761`, 65),
  `capture_io.py` (`56b1a0b`, 68), `analyse.py` (`6e941a8`, 75), `score.py`
  (`98baa52`, 78), spawner check after the scene 32 incident (`9aa0eb1`, 79).
- 2026-11-30: Hajj assets (`c941abc`, 83; `727144a`, 85).
