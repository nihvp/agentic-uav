# ADR-0012: Use ENU/FLU inside ROS and the agent, NED/FRD only at the PX4 boundary, with all conversions in `common/frames.py` and `perception/camera_model.py`

- **Status:** Accepted
- **Date:** 2026-11-03
- **Related:** ADR-0002 (the rebuild replaced v0's unconverted setpoints), ADR-0004 (PX4 and `px4_msgs` define the NED side), ADR-0008 (camera mount pitch used in the camera transform), ADR-0009 (the action layer converts at the PX4 boundary), ADR-0011 (heading accuracy that every conversion depends on), ADR-0013 (perception places objects in the ENU map frame), ADR-0017 (LLM tools use map-frame coordinates), ADR-0021 (conversions are ROS-free and unit-tested), ADR-0022 (scenes are laid out in the map frame)
- **Evidence:** `e345770` (`common/frames.py`, interfaces in ENU), `524ee48` (`perception/camera_model.py`); `src/agentic_uav/agentic_uav/common/frames.py`, `src/agentic_uav/agentic_uav/perception/camera_model.py`, `src/agentic_uav/agentic_uav/action/offboard.py`, `src/agentic_uav/agentic_uav/action/action_node.py`, `src/agentic_uav/agentic_uav/perception/perception_node.py`, `src/agentic_uav/agentic_uav/experiment/capture.py`, `src/agentic_uav/agentic_uav/experiment/scenes.py`, `src/agentic_uav_interfaces/action/NavigateTo.action`, `src/agentic_uav_interfaces/msg/FlightTelemetry.msg`, `src/agentic_uav/agentic_uav/reasoning/prompts.py`, `src/agentic_uav/test/test_frames.py`, `src/agentic_uav/test/test_perception.py`, `src/agentic_uav/test/test_experiment.py`, `docs/REBUILD_PLAN.md` (package layout, Phase 2)

## Context

Terms: a *frame* is a coordinate system. ROS 2 (Robot Operating System 2) is the robot
middleware. PX4 is the autopilot. ENU means east-north-up, NED north-east-down, FLU
forward-left-up and FRD forward-right-down. The two use different conventions (from
the `frames.py` and `camera_model.py` docstrings):

| Frame | Axes | Yaw |
|---|---|---|
| ENU (ROS map) | x east, y north, z up | 0 = east, counter-clockwise positive |
| NED (PX4 local position) | x north, y east, z down | 0 = north, clockwise positive |
| FLU (ROS body) | x forward, y left, z up | |
| FRD (PX4 body) | x forward, y right, z down | |

The camera adds two more frames (`camera_model.py`): `camera_link` (x forward, mounted on
the body and pitched down) and the *optical* frame (x right, y down, z forward), which is
what image pixels and depth refer to.

Other terms: LLM means large language model. SITL (software-in-the-loop) runs PX4
against the simulator. SDF (Simulation Description Format) is Gazebo's world file
format. `tf2` (TF) is the standard ROS library that publishes frames and the transforms
between them.

Mixing these up flips axes or turns headings by 90 degrees. The v0 prototype (branch
`archive/v0`) did no ENU-to-NED conversion. Its `action_node.py` copied an ENU target
(z positive up) straight into a `PoseStamped` on `/fmu/in/trajectory_setpoint`. v0's
`scene_graph_builder.transform_camera_to_world` turned optical points into body points
with no camera pitch. The rebuild plan lists `common/frames.py` ("ENU <-> NED
conversions (PX4 is NED)") in the package layout, and Phase 2 says to "convert NED ->
ENU via `common/frames.py`".

## Decision

**Everything inside ROS and the agent uses ENU and FLU.** The map frame is ENU, in
metres, with its origin at PX4 home (the takeoff point):

- `NavigateTo.action`: "Fly to a position in the map frame (ENU, metres, origin = PX4
  home)"; `yaw` in radians, "ENU, 0 = east, CCW positive".
- `FlightTelemetry.msg`: pose and velocity in the "Map frame (ENU)"; header
  `frame_id = "map"`.
- The scene graph from `perception_node` has `frame_id = "map"`.
- The LLM prompt (`prompts.py`): "Map frame: metres, x east, y north, z up, origin at
  home (the takeoff point)". The `navigate_to` tool description in `reasoning_node.py`
  gives `yaw_deg` as "map frame: 0 = east/+x, 90 = north/+y".
- Paper scenes (`scenes.py`) store viewpoints and people in the ENU map frame, and
  captures store `position_map` and `heading_map_deg` (`capture.py`).

**NED and FRD appear only where PX4 data enters or leaves.**

- `offboard.py` keeps PX4's position and heading in NED as received. `go_to()` converts
  the ENU target and yaw to NED, `tick()` outputs NED setpoints, and `position_enu`
  converts back.
- `action_node.py` converts PX4's NED velocity and heading to ENU for telemetry.
- `perception_node.py` and `capture.py` keep the PX4 position (NED) and attitude
  quaternion (FRD to NED) and pass them to `camera_pose_world()`. That function returns
  the camera pose in the ENU map frame.

**Conversions live in two modules.**

- `common/frames.py` (scalars and tuples): `enu_to_ned` and `ned_to_enu` (swap x and
  y, negate z; the same operation both ways), `yaw_enu_to_ned` and `yaw_ned_to_enu`
  (both `pi/2 - yaw`, wrapped), and `wrap_pi`.
- `perception/camera_model.py` (NumPy matrices): `R_ENU_NED`, `R_FRD_FLU`,
  `R_CAMLINK_OPTICAL`, `quat_to_rot` (PX4 `[w, x, y, z]`), a pitch rotation about y,
  and `camera_pose_world(pos_ned, q_ned_frd, mount_xyz, mount_pitch)`, which returns
  `(t, R)` with `p_world = R @ p_optical + t`.

Two places use the same geometry without importing these modules:

- `scenes.py` has its own small pinhole projection in a view-aligned ENU frame. Its
  docstring says it uses the standard library only because the sim container has no
  NumPy. A test checks it against `camera_model.py` (see Verification).
- `reasoning_node.py` reads the ENU heading from the telemetry quaternion
  (`2 * atan2(q.z, q.w)`). This stays in ENU and does not cross to NED.

## Alternatives considered

- **No conversion (v0).** v0 sent ENU positions to a PX4 topic as they were, and
  projected camera points with no mount pitch. Replaced by the rebuild (`e345770`), which
  converts at the boundary.
- Not evaluated: the ROS `tf2` transform tree (no TF frames are broadcast in this
  repo), PX4's own frame-conversion helper libraries, or running the whole stack in
  NED. The record does not show these being considered.

## Consequences

### Positive

- One convention for people, the LLM and the world files. The run guide lists the world
  objects in map coordinates (survivor at (8.0, 4.0)), and those are the same numbers the
  LLM flies to.
- PX4 conventions stay at the edge, in a few named functions with unit tests.
- Both modules are free of ROS, so they are tested with plain pytest (ADR-0021).

### Negative and risks

- **The same mapping is written twice.** `frames.enu_to_ned` (tuples) and `R_ENU_NED`
  (matrix) both encode ENU to NED. `scenes.py` holds a third copy of the camera
  geometry. Only the `scenes.py` copy has a cross-check test. The title's "all
  conversions in two files" is true for NED/ENU, but not for camera geometry.
- **Map frame equals Gazebo world coordinates by assumption.** The docs treat them as
  the same (`RUN_GUIDE.md`: "home = 0,0"), and the spawner places people at map
  coordinates in Gazebo. Likely reason (inferred): the vehicle spawns at the world
  origin, so PX4 home and the Gazebo origin coincide. The record does not state this
  assumption or check it.
- **Every conversion trusts PX4's heading.** A heading error rotates everything placed
  in the map. This happened in Phase 3 run 3 (ADR-0011).
- Unit mix at the LLM edge: the tool takes degrees, `NavigateTo` takes radians;
  `reasoning_node.py` converts with `math.radians`.
- No TF tree is published, so standard ROS tools cannot show the frames together
  (inferred from the absence of TF code).

### Follow-ups

- None recorded in the docs. Open items 2 and 3 in `REBUILD_PLAN.md` (topic names) are
  about naming, not frames.

## Verification

- `src/agentic_uav/test/test_frames.py`: `test_position_round_trip` (ENU (1, 2, 3) is
  NED (2, 1, -3) and back) and `test_yaw_east_is_ned_quarter_turn` (ENU yaw 0 is NED
  pi/2; round trip).
- `src/agentic_uav/test/test_perception.py`:
  `test_optical_axis_hits_ground_ahead_of_pitched_camera`,
  `test_heading_and_mount_offset_rotate_with_body` (facing east, image right is south),
  `test_detection_lands_at_true_world_position_and_decays_out_of_view`.
- `src/agentic_uav/test/test_experiment.py`:
  `test_generator_projection_matches_camera_model` (the `scenes.py` projection agrees
  with `camera_pose_world` within 0.5 px).
- `src/agentic_uav/test/test_offboard.py`: `test_takeoff_then_navigate` (ENU goal
  (8, 4, 5) gives NED position (4, 8, -5)) and
  `test_navigate_with_heading_waits_until_turned` (ENU yaw 0 is NED pi/2).
- In SITL: Phase 1 flights reached ENU goals (`45370ed`; GPU VM re-check 0.47 m from
  (3, 4, 5)). Phase 2 placed the survivor 0.3-0.5 m from its SDF position (`524ee48`),
  and 0.18 m after the heading fix (`a0162ed`).
