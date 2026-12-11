# Architecture Decision Records

This folder records the significant decisions behind the agentic UAV stack and the
reproduction of Koubaa & Gabr, "Agentic UAVs" (arXiv 2509.13352): what was decided,
why, what else was considered, and what it costs. Each record cites the commits and
files that implement it, so every claim can be checked against the code.

How the records work (format, statuses, numbering, how to supersede one) is itself a
decision: [ADR-0001](0001-record-architecture-decisions.md). In short:

- One decision per file, `NNNN-short-slug.md`. Numbers are identifiers, grouped by
  topic, not a timeline; the **Date** line gives when the decision was first made.
- Sections: Context, Decision, Alternatives considered, Consequences (positive,
  negative and risks, follow-ups), Verification, and History when the decision changed.
- Statuses: **Accepted**; **Accepted, amended** (changed since, see the Status line and
  History); **partly built** (accepted, but parts are still to do); **Proposed**
  (agreed direction, not yet in force); **Superseded by ADR-XXXX**.
- ADR-0001 to ADR-0031 were written on 2026-12-11, retrospectively, from the code,
  docs and git history. New decisions start at ADR-0032 and land in the same change as
  the code they describe.

## Start here

New to the project? Read these five first:

1. [ADR-0002](0002-rebuild-from-clean-skeleton-no-ground-truth.md): the ground rule. No layer reads simulator ground truth or fakes a result.
2. [ADR-0003](0003-five-layer-architecture-ros2-nodes.md): the five layers and how they talk.
3. [ADR-0009](0009-action-layer-sole-owner-of-px4-offboard-control.md): why only one component may command the autopilot.
4. [ADR-0017](0017-react-agent-loop-over-one-tool-registry.md): how the LLM acts through tools.
5. [ADR-0027](0027-paper-reproduction-end-goal-plan-a-then-b.md): the project's end goal and current plan.

## Index

### Foundations and process

| ADR | Decision | Status | Date |
|---|---|---|---|
| [0001](0001-record-architecture-decisions.md) | Record architecture decisions as ADRs in `docs/adr/` | Accepted | 2026-12-11 |
| [0002](0002-rebuild-from-clean-skeleton-no-ground-truth.md) | Rebuild from a clean skeleton, archive the v0 prototype, and forbid any layer from reading simulator ground truth or faking an outcome | Accepted | 2026-11-03 |
| [0003](0003-five-layer-architecture-ros2-nodes.md) | Split the agent into five layers (perception, reasoning, action, integration, learning), each a separate ROS 2 node talking through custom interfaces in `agentic_uav_interfaces` | Accepted, amended | 2026-11-01 |
| [0021](0021-ros-free-core-logic-plain-pytest.md) | Keep core logic in ROS-free Python modules so it runs under plain pytest, with ROS nodes as thin adapters | Accepted | 2026-11-03 |
| [0027](0027-paper-reproduction-end-goal-plan-a-then-b.md) | Make reproducing Koubaa & Gabr the end goal, and since the 2026-11-30 supervisor meeting match the paper's simulation first (Plan A), then add measured improvements (Plan B) | Accepted, partly built | 2026-11-23 |
| [0029](0029-branch-model-main-holds-v0-rebuild-and-paper-sim-unmerged.md) | Branch model: `main` still holds the v0 prototype; the rebuild is stacked on `rebuild` and then `paper-sim`, and nothing has been merged | Accepted | 2026-11-03 |

### Platform and runtime

| ADR | Decision | Status | Date |
|---|---|---|---|
| [0004](0004-simulation-stack-jazzy-harmonic-px4-1-16.md) | Simulate with ROS 2 Jazzy, Gazebo Harmonic and PX4 SITL v1.16 (`gz_x500_depth`), connected by uXRCE-DDS with `px4_msgs` pinned to `release/1.16` | Accepted, amended | 2026-11-03 |
| [0005](0005-docker-compose-runtime.md) | Run everything with Docker Compose: `sim`, `agent` and `llm` services on host networking, with an NVIDIA overlay added by `scripts/run.sh` | Accepted, amended | 2026-11-03 |
| [0006](0006-remote-ubuntu-gpu-vm.md) | Move from the Fedora aarch64 UTM VM to a remote Ubuntu x86_64 NVIDIA GPU VM; edit on the Mac, push, `git pull` and run on the VM | Accepted | 2026-11-15 |
| [0007](0007-headless-egl-gazebo-server-mesa-gui.md) | The Gazebo server renders headless through EGL on the NVIDIA GPU, PX4 attaches in standalone mode, the GUI renders with Mesa; mount the NVIDIA glvnd EGL vendor file | Accepted, amended | 2026-11-16 |
| [0030](0030-version-pinning-px4-stack-pinned-ml-stack-unpinned.md) | Pin the PX4/ROS simulation stack by tag, but leave Python packages, torch, the Ollama image, LLM model tags and YOLO weights unpinned; result files record no versions | Accepted, partly built | 2026-11-03 |

### Flight and simulation

| ADR | Decision | Status | Date |
|---|---|---|---|
| [0008](0008-patch-x500-depth-camera-at-sim-start.md) | Patch the `x500_depth` camera at sim start: pitched 45 degrees down, RGB 640x360 at 10 Hz, regenerated from pristine `.orig` copies | Accepted | 2026-11-03 |
| [0009](0009-action-layer-sole-owner-of-px4-offboard-control.md) | The action layer is the sole owner of PX4 offboard control | Accepted, amended | 2026-11-03 |
| [0010](0010-px4-sitl-parameters-applied-after-startup.md) | Apply PX4 SITL parameters from `PX4_PARAM_*` environment variables after PX4 has started | Accepted, amended | 2026-11-03 |
| [0011](0011-heading-only-mag-fusion-and-calibrated-declination.md) | Estimate heading with heading-only magnetometer fusion (`EKF2_MAG_TYPE=1`) and a fixed declination calibrated to 8.0 degrees | Accepted | 2026-11-22 |
| [0012](0012-enu-flu-inside-ned-frd-at-px4-boundary.md) | Use ENU/FLU inside ROS and the agent, NED/FRD only at the PX4 boundary, with all conversions in `common/frames.py` and `perception/camera_model.py` | Accepted | 2026-11-03 |

### Perception, integration and learning

| ADR | Decision | Status | Date |
|---|---|---|---|
| [0013](0013-perception-probabilistic-scene-graph-from-sensor-data.md) | Perception builds a probabilistic scene graph from sensor data only (camera, depth, PX4 pose) | Accepted, amended | 2026-11-03 |
| [0014](0014-detectors-hsv-colour-and-yolov11-person.md) | Detect with a labelled HSV colour detector for the coloured stand-ins and YOLOv11s for people, chosen by parameter; every detection names its source | Accepted, amended | 2026-11-03 |
| [0019](0019-integration-layer-real-mcp-server-with-mock-backends.md) | The integration layer is a real MCP server (`mcp` SDK, FastMCP, stdio) whose back-ends are mocks labelled `[MOCK]` | Proposed (partly built) | 2026-11-03 |
| [0020](0020-learning-layer-persistent-vector-store.md) | The learning layer is a persistent JSONL vector store on a Docker volume, with all-MiniLM-L6-v2 embeddings, a deterministic hashing fallback, seeded SOPs and `rag_query`/`rag_insert` services | Accepted, partly built | 2026-11-03 |

### Reasoning (LLM)

| ADR | Decision | Status | Date |
|---|---|---|---|
| [0015](0015-provider-agnostic-llm-interface.md) | Talk to every LLM through one `LLMProvider.complete` interface, with a local Ollama server behind an OpenAI-compatible adapter as the default | Accepted, amended | 2026-11-03 |
| [0016](0016-llm-model-selection-and-thinking-policy.md) | Run one local tool-calling model sized for the shared 16 GB GPU (now `qwen3-vl:8b`), keep thinking on for missions, and gate every model with `llm_check` | Accepted, amended | 2026-11-15 |
| [0017](0017-react-agent-loop-over-one-tool-registry.md) | Run missions as a ReAct loop over one `ToolRegistry` whose tools wrap real ROS calls and return the real outcome | Accepted, amended | 2026-11-03 |
| [0018](0018-mission-memory-and-context-budget.md) | Keep a mission sighting log (`known_objects`, `above`) and compact the history so every mission fits the LLM context | Accepted, amended | 2026-11-16 |

### Paper reproduction

| ADR | Decision | Status | Date |
|---|---|---|---|
| [0022](0022-paper-reproduction-seeded-balanced-scene-set.md) | Reproduce the paper on a seeded, balanced 44-scene set whose ground truth only the evaluation harness reads, never the systems under test | Accepted, amended | 2026-11-23 |
| [0023](0023-capture-via-action-layer-analyse-offline.md) | Capture frames by flying through the action layer to a steady hover, then analyse every system offline on the same saved frame | Accepted, amended | 2026-11-23 |
| [0024](0024-local-models-only-for-reproduction.md) | Use local vision models only for the paper reproduction, with qwen3-vl:8b as the main agentic system | Accepted, amended | 2026-11-23 |
| [0025](0025-scoring-paper-metrics-plus-correctness.md) | Score with the paper's metrics and tests, and add correctness against the ground truth | Accepted, amended | 2026-11-23 |
| [0026](0026-hajj-style-world.md) | Add a Hajj-style world (procedural sand, white-clad people) for closer fidelity to the paper | Accepted, amended | 2026-11-30 |
| [0028](0028-experiment-data-stays-on-vm-commit-scenes-figures-numbers.md) | Keep raw captures and per-sample results git-ignored on the VM; commit only `scenes.json`, hand-copied figures and transcribed numbers | Accepted, amended | 2026-11-23 |
| [0031](0031-harness-changes-world-between-samples-only.md) | The evaluation harness may change the simulated world between samples (spawn and remove models through Gazebo services), but never during a sample, and no agent layer may change it at all | Accepted, amended | 2026-11-23 |

## Open items across the set

Decisions that are recorded but not finished, so their status will change:

- Integration (MCP) is not connected to the reasoning layer ([ADR-0019](0019-integration-layer-real-mcp-server-with-mock-backends.md)).
- The learning layer does not yet write after-mission reports back ([ADR-0020](0020-learning-layer-persistent-vector-store.md)).
- Plan A beyond the faster-model rerun, and all of Plan B, are not started; the Hajj world is built but not yet captured ([ADR-0026](0026-hajj-style-world.md), [ADR-0027](0027-paper-reproduction-end-goal-plan-a-then-b.md)).
- Tool and model versions are not pinned or recorded with results ([ADR-0030](0030-version-pinning-px4-stack-pinned-ml-stack-unpinned.md)).
- The offboard-loss timeout of 3 s is a workaround from the Fedora VM, meant to return to PX4's default ([ADR-0010](0010-px4-sitl-parameters-applied-after-startup.md)).
