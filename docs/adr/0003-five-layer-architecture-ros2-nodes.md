# ADR-0003: Split the agent into five layers (perception, reasoning, action, integration, learning), each a separate ROS 2 node talking through custom interfaces in `agentic_uav_interfaces`

- **Status:** Accepted, amended 2026-11-03 (rebuild: actions and services that return results replace v0's one-way command topic; launch toggles per layer; integration not launched) and 2026-11-30 (the launch file points the camera bridge at the world in `PX4_GZ_WORLD`)
- **Date:** 2026-11-01
- **Related:** ADR-0002 (the rebuild that reshaped the interfaces), ADR-0009 (action layer owns PX4 control), ADR-0013 (perception output), ADR-0017 (the reasoning loop that calls the other layers as tools), ADR-0019 (integration layer, MCP), ADR-0020 (learning layer), ADR-0021 (core logic kept outside the nodes), ADR-0005 (`AGENT_LAUNCH_ARGS` in compose)
- **Evidence:** `8786d3f`, `c67057b`, `e345770`, `45370ed`, `72bca1f`, `c941abc`; `src/agentic_uav_interfaces/`, `src/agentic_uav_bringup/launch/agent.launch.py`, `src/agentic_uav_bringup/config/params.yaml`, `src/agentic_uav/setup.py`, `src/agentic_uav/agentic_uav/{action,perception,reasoning,integration,learning}/`, `compose.yaml`, `README.md`, `docs/REBUILD_PLAN.md` (Architecture)

## Context

The project builds an agentic UAV (unmanned aerial vehicle): an LLM (large language
model) decides what the drone does, based on what its sensors show. That needs very
different kinds of work: turning camera and depth images into objects, deciding on
actions, flying the vehicle through PX4 (the autopilot), calling external services,
and remembering procedures and past missions. These run at different rates (PX4
setpoints at 20 Hz and perception at 5 Hz in `params.yaml`; one LLM step took ~2 s
with thinking off and 25-40 s with thinking on, per `docs/REBUILD_PLAN.md`) and have
different dependencies (PyTorch, an LLM client, `px4_msgs`).

The five-layer split was in place from the first commit (`8786d3f`, 2026-11-01, "Setup
files for 5 layer architectureand ROS", typo as in the commit); the v0 README already
describes the same five layers. In that commit the messages and services lived inside
the `agentic_uav` package itself (`src/agentic_uav/msg/`, `src/agentic_uav/srv/`).
The record does not state why five layers, or these five, were chosen. The rebuild
(`e345770`) kept the split and changed how the layers talk.

In v0 the layers talked mostly one way. Reasoning published an `AgentCommand` message
on `/action/agent_command` and did not get the outcome back. MCP tools were ROS
services (`ListMCPTools`, `ExecuteMCPTool`) backed by canned responses.

## Decision

Each layer is its own ROS 2 node, in its own Python sub-package of
`src/agentic_uav/agentic_uav/`. The nodes communicate only through ROS topics,
services and actions defined in the separate interface package
`agentic_uav_interfaces`. The split was made in v0 but left uncommitted; it was first
committed with the v0 archive (`c67057b`, 2026-11-03).

| Layer | Node / entry point | Provides | Uses |
|---|---|---|---|
| Action | `action_node` | `/action/navigate_to` (action `NavigateTo`), `/action/flight_command` (service `FlightCommand`: `TAKEOFF`, `HOLD`, `LAND`, `RTL`), `/action/telemetry` (`FlightTelemetry`, every 0.2 s) | PX4 over uXRCE-DDS: `/fmu/in/offboard_control_mode`, `/fmu/in/trajectory_setpoint`, `/fmu/in/vehicle_command`; `/fmu/out/vehicle_status_v1`, `/fmu/out/vehicle_local_position`, `/fmu/out/battery_status` |
| Perception | `perception_node` | `/perception/scene_graph` (`ProbabilisticSceneGraph` of `SceneNode`, `SceneEdge`, `BoundingBox3D`) | `/camera/image`, `/camera/depth`, `/camera/camera_info`, `/camera/depth/camera_info` (from `ros_gz_bridge`), PX4 local position and attitude |
| Reasoning | `reasoning_node` | `/reasoning/run_mission` (service `RunMission`: goal in, success, summary, `trace_json` out) | scene graph, telemetry, `NavigateTo`, `FlightCommand`, `/learning/rag_query` |
| Learning | `learning_node` | `/learning/rag_query` (`RAGQuery`), `/learning/rag_insert` (`RAGInsert`) | vector store at `/data/memory.jsonl` |
| Integration | `mcp_server` (console script) | MCP tools over stdio: `weather_advisory`, `emergency_alert_dispatch`, both labelled `[MOCK]` | nothing yet |

The reasoning layer reaches the other layers only through tools registered in one
`ToolRegistry`: `get_telemetry`, `get_scene_graph`, `takeoff`, `navigate_to`, `scan`,
`hold`, `land`, `return_to_launch`, `query_memory` (ADR-0017). Each tool calls a ROS
action or service and returns its real result.

`agent.launch.py` starts the camera bridge and four nodes: `action`, `perception`,
`reasoning`, `learning`. Each has a launch argument with default `true`, plus
`bridge`. Compose passes `AGENT_LAUNCH_ARGS`, for example
`"perception:=false reasoning:=false learning:=false"` for flight only. All node
parameters live in `src/agentic_uav_bringup/config/params.yaml`, one block per node.
Since `c941abc` the launch file rewrites the bridge's Gazebo topic names for the world
in `PX4_GZ_WORLD`.

**Implementation status (2026-12-11).**

- Action: implemented and flown in SITL (Phase 1).
- Perception: implemented (Phase 2). Colour detector and YOLO, chosen by the
  `detector` parameter (`color+yolo` in `params.yaml`).
- Reasoning: implemented; Phase 3 acceptance (~10 repeated missions) not yet done.
- Learning: node and both services exist and are launched. The reasoning layer only
  queries; writing an after-action report back after each mission (Phase 5) is not
  implemented (`reasoning_node` has no `RAGInsert` client).
- Integration: the MCP server exists with two mock tools. It is not in the launch
  file, and the reasoning layer does not connect to it (Phase 4 partly done: server
  only, no client, acceptance not run; ADR-0019; `README.md`: "not yet wired in").

## Alternatives considered

- **v0's one-way command topic** (`AgentCommand` on `/action/agent_command`, plus
  `TriggerReActCycle`). Replaced in `e345770` by the `NavigateTo` action and the
  `FlightCommand` and `RunMission` services, because the plan requires that "the tool
  is a ROS action or service whose response (success, failure, feedback) becomes the
  observation" (`docs/REBUILD_PLAN.md`).
- **MCP tools as ROS services** (v0 `ListMCPTools`, `ExecuteMCPTool`, token check in
  `mcp_server_registry.py`). Replaced by a real MCP server using the `mcp` Python SDK
  (ADR-0019).
- **A relay node next to the action layer** (v0 `ros_to_gz_relay.py`). Removed so
  that one node owns control (ADR-0009).
- Not evaluated: running all layers in one process, or fewer layers. The record does
  not show these being considered.

## Consequences

### Positive

- Layers can be switched off for focused tests: flight only, or flight and perception
  without an LLM (`docs/RUN_GUIDE.md`).
- The paper reproduction reuses the layers instead of bypassing them: its capture step
  flies through `NavigateTo` and reads PX4 pose like perception does (ADR-0023).
- Interfaces are typed and documented in the `.msg`/`.srv`/`.action` files (for example
  `NavigateTo.action` states ENU, metres, origin = PX4 home).

### Negative and risks

- Only four of the five layers run. "Five layers" describes the design, not today's
  running system.
- Tool handlers live in `reasoning_node.py` (326 lines) and depend on ROS, so they are
  not covered by unit tests (ADR-0021).
- Changing an interface means rebuilding `agentic_uav_interfaces`; compose sets
  `REBUILD_ON_START=1` so the agent container runs `colcon build` at start.
- The learning layer is optional; `query_memory` fails with a clear error when it is
  off, and the LLM must cope.

### Follow-ups

- Phase 4: reasoning connects as an MCP client and merges MCP tools into its registry;
  accept when the MCP inspector lists the tools and the agent calls one in a mission.
- Phase 5: write an after-action summary through `/learning/rag_insert`; accept when a
  second mission retrieves the first mission's report after a restart.
- Phase 6: scenario runner and CI (continuous integration) for the unit tests.

## Verification

- Phase 1 re-check on the remote VM (2026-11-16): takeoff to 5 m, `NavigateTo`
  (3, 4, 5) reached at 0.47 m (inside 0.5 m), RTL accepted, no failsafes.
- Phase 2 re-check: survivor placed 0.33 m from its SDF position (2026-11-16), 0.18 m
  after the heading fix (2026-11-22).
- Phase 3 run 3: takeoff, scan, `navigate_to`, finish in 4 steps through the tools,
  but a false positive caused by heading drift (`docs/REBUILD_PLAN.md`).
- No automated test starts the launch file or checks the ROS wiring.

## History

- 2026-11-01: v0 commits the five layers as five nodes, all started by
  `agentic_uav.launch.py` (including `mcp_integration_node`); interfaces inside the
  `agentic_uav` package; reasoning publishes `AgentCommand` on `/action/agent_command`
  and calls MCP tools through the `ExecuteMCPTool` service of `mcp_integration_node`,
  which also serves `ListMCPTools` (`8786d3f`).
- 2026-11-03: the interface package split is committed with the v0 archive
  (`c67057b`). The rebuild skeleton (`e345770`) replaces the one-way command topic and
  the MCP services with the `NavigateTo` action and the `FlightCommand` and
  `RunMission` services, adds per-layer launch arguments in `agent.launch.py`, and
  launches four nodes (the MCP server is a separate console script, not launched).
  `45370ed` adds `AGENT_LAUNCH_ARGS` in compose to run a subset of layers.
- 2026-11-15: the `scan` tool is added to the reasoning layer (`72bca1f`).
- 2026-11-30: the launch file points the camera bridge at the world in
  `PX4_GZ_WORLD` (`c941abc`).
