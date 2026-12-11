# ADR-0009: The action layer is the sole owner of PX4 offboard control

- **Status:** Accepted, amended 2026-11-15 (heading tolerance for goals; `last_event` in telemetry names the PX4 mode after a takeover)
- **Date:** 2026-11-03
- **Related:** ADR-0002 (the rebuild and its ground rule removed v0's competing controllers), ADR-0003 (action is one of the five layers), ADR-0004 (PX4 and `px4_msgs` over uXRCE-DDS), ADR-0010 (PX4 failsafe parameters that act when setpoints stop), ADR-0011 (the PX4 heading this layer reports), ADR-0012 (ENU at the interface, NED to PX4), ADR-0017 (the LLM tools call this layer), ADR-0021 (the state machine is ROS-free), ADR-0023 (paper captures fly through this layer)
- **Evidence:** `e345770` (introduced), `45370ed` (first flight in SITL), `72bca1f` (amendment); `src/agentic_uav/agentic_uav/action/offboard.py`, `src/agentic_uav/agentic_uav/action/action_node.py`, `src/agentic_uav_interfaces/action/NavigateTo.action`, `src/agentic_uav_interfaces/srv/FlightCommand.srv`, `src/agentic_uav_interfaces/msg/FlightTelemetry.msg`, `src/agentic_uav_bringup/config/params.yaml` (`action_node`), `src/agentic_uav/test/test_offboard.py`, `docs/REBUILD_PLAN.md` ("Key differences from v0", Phase 1)

## Context

Terms: PX4 is the autopilot. SITL (software-in-the-loop) runs PX4 against a simulated
vehicle. *Offboard mode* is the PX4 mode in which an outside program sends the
setpoints (targets) that PX4 flies to. PX4 leaves offboard mode if the setpoints stop.
A *setpoint* is a target position, velocity or heading. ROS 2 (Robot Operating
System 2) is the robot middleware. A ROS *action* is a long request with feedback and a
result; a *service* is a short request and reply. ENU (east-north-up) and NED
(north-east-down) are the two coordinate conventions (ADR-0012). QoS (quality of
service) is the ROS setting for how messages are delivered. uXRCE-DDS is the bridge that
carries PX4's internal messages to ROS 2 as `px4_msgs`. MAVROS and MAVSDK are other
PX4 interfaces that use the MAVLink protocol. LLM means large language model.

In the v0 prototype (branch `archive/v0`) several paths moved the vehicle at once:

- `action_node.py` published a `PoseStamped` on `/fmu/in/trajectory_setpoint` and on
  `/mavros/setpoint_position/local`. It also published `Twist` velocities to Gazebo's
  `/model/agentic_uav/cmd_vel`, and forwarded manual `/cmd_vel` to Gazebo.
- `src/ros_to_gz_relay.py` drove Gazebo physics directly from `/cmd_vel` and agent
  commands, polled Gazebo for poses, and moved ("teleported") the survivor.

`REBUILD_PLAN.md` lists `ros_to_gz_relay.py` as "competing controller + survivor
teleporting" and deletes it. The plan's first key difference from v0 is "One control
owner".

## Decision

Only `action_node` sends commands to PX4. It is the single owner of offboard control.
No other node publishes on `/fmu/in/*`. No component sends velocities to Gazebo, and no
component runs flight CLI subprocesses (`REBUILD_PLAN.md`). PX4 does the actual flight
control (docstring of `offboard.py`).

**Split into two parts.**

- `offboard.py`: `OffboardController`, a state machine with no ROS imports. It takes PX4
  state through `update_position()` and `update_status()`. Each `tick()` returns what to
  publish: whether to stream `OffboardControlMode`, the `TrajectorySetpoint` in NED, and
  any `VehicleCommand`s. PX4 constants are copied in, so `px4_msgs` is not needed for
  tests.
- `action_node.py`: the ROS wrapper. It subscribes to PX4 topics, calls `tick()` on a
  timer, publishes the output, and serves the interfaces below.

**Setpoints.** The node ticks at `rate_hz: 20.0`. While flying it streams
`OffboardControlMode` with `position = True` and a `TrajectorySetpoint` that holds a
position and yaw only (velocity, acceleration, jerk and yaw rate are NaN). PX4 topics
use best-effort, transient-local QoS with depth 1 (`PX4_QOS` in `action_node.py`).

**States** (`State` in `offboard.py`):

| State | Meaning |
|---|---|
| `IDLE` | on the ground or disarmed |
| `STARTING` | streaming setpoints before switching to offboard and arming |
| `TAKING_OFF` | climbing to the takeoff altitude |
| `HOLDING` | holding a position |
| `NAVIGATING` | flying to a `NavigateTo` goal |
| `HANDED_OFF` | LAND or RTL handed to PX4's own automatic modes |
| `EXTERNAL` | PX4 left offboard mode (failsafe or pilot) |

Takeoff streams `preroll_ticks = 10` setpoints. It then sends `DO_SET_MODE` (offboard)
and `ARM`. If PX4 has not confirmed offboard and armed within `start_timeout_s = 5.0`,
the state returns to `IDLE` with an error. The takeoff target is the current horizontal
position at the requested altitude, with the current heading. After PX4 confirms
offboard, any switch away from it moves the state to `EXTERNAL` and aborts the active
goal. The node then writes PX4's new mode into `last_event`, for example `AUTO_LAND`.

**LAND and RTL go to PX4.** `land()` and `rtl()` send `NAV_LAND` or
`NAV_RETURN_TO_LAUNCH` (RTL: return to launch) and enter `HANDED_OFF`. Setpoint
streaming stops. When PX4 disarms, the state returns to `IDLE`.

**Interfaces.**

- `/action/navigate_to` (`NavigateTo` action): target in the ENU map frame (metres,
  origin = PX4 home), `yaw` in radians (NaN keeps the heading), `acceptance_radius`
  (<= 0 uses the default). Feedback: `distance_remaining`, `current_position`. Result:
  `success`, `message`, `final_position`. A new goal pre-empts the old one. Cancel or
  `nav_timeout_s: 120.0` makes the vehicle hold its position.
- `/action/flight_command` (`FlightCommand` service): `TAKEOFF` (with `altitude`),
  `HOLD`, `LAND`, `RTL`.
- `/action/telemetry` (`FlightTelemetry`, 5 Hz): armed, PX4 navigation state,
  controller state, ENU pose and velocity, battery, `geofence_ok`, `is_in_air`,
  `last_event`.

**Limits** (`params.yaml`): `takeoff_altitude: 4.0`, `acceptance_radius: 0.5`,
`geofence_radius: 150.0` (horizontal, from home), `geofence_max_alt: 25.0`,
`min_nav_altitude: 1.0`. A goal with a heading is reached only when the heading is
within `yaw_tolerance = 0.15` rad. `go_to()` rejects goals while taking off, before
takeoff, below the minimum altitude, or outside the geofence. `takeoff()` rejects an
altitude above the ceiling.

## Alternatives considered

- **Several controllers at once (v0).** v0 published to PX4, MAVROS and Gazebo velocity
  control together, and ran a separate relay that drove Gazebo directly. Rejected:
  `REBUILD_PLAN.md` calls the relay a "competing controller" and deletes it.
- **v0's own position controller.** v0's `PX4Controller.compute_step` turned position
  error into a velocity with a simple proportional controller and drove Gazebo with it.
  Its battery level was simulated (it fell by 0.005 per update). The rebuild sends
  position setpoints and leaves flight control to PX4, and reads the battery from PX4's
  `battery_status`.
- **Fly LAND and RTL in offboard.** Not taken. They are handed to PX4's automatic modes
  (`HANDED_OFF`). The record does not state the reason.
- Not evaluated: MAVROS or MAVSDK instead of uXRCE-DDS with `px4_msgs`; velocity
  setpoints; a separate safety node beside the controller. The record does not show
  these being compared.

## Consequences

### Positive

- One place decides what PX4 is told. Callers (the LLM tools in `reasoning_node.py`,
  the paper `capture.py`) command flight only through `NavigateTo` and `FlightCommand`
  and read `/action/telemetry`. Some components also read PX4 output topics directly
  (`capture.py` and `perception_node.py` subscribe to `/fmu/out/*`), but no other file
  in the repo publishes on `/fmu/in`.
- Results are real outcomes. A goal succeeds only when PX4's reported position is
  within the radius (and heading tolerance). It fails on pre-emption, cancel, timeout or
  PX4 takeover.
- The state machine is tested without ROS or a simulator (ADR-0021).
- `last_event` tells the operator and the LLM why flight stopped, for example a PX4
  failsafe (`RUN_GUIDE.md` troubleshooting).

### Negative and risks

- **If `action_node` stops, setpoints stop.** PX4 then runs its offboard-loss failsafe
  (ADR-0010). `RUN_GUIDE.md` rule: "Never restart `agent` mid-flight."
- **The geofence only checks targets.** `geofence_ok()` is used to reject goals and is
  reported in telemetry. Nothing acts if the vehicle drifts outside. The plan's "PX4's
  own geofence params" are not set in `compose.yaml`.
- **Battery limits are not in this layer.** The battery gates (`MIN_BATTERY_TAKEOFF =
  30.0`, `MIN_BATTERY_NAVIGATE = 20.0`) are in the reasoning tools
  (`reasoning_node.py`). Other callers of the action layer are not gated.
- The `NavigateTo` handler polls every 0.2 s inside the executor thread. It relies on
  `MultiThreadedExecutor` and a re-entrant callback group.
- `FlightCommand` returns as soon as a command is accepted, not when it is done. The
  reasoning layer waits on telemetry for the outcome (`reasoning/flight_waits.py`).

### Follow-ups

- Phase 1 acceptance in `REBUILD_PLAN.md`: "Killing the agent container triggers PX4
  offboard-loss failsafe (not a crash)." No result is recorded.
- Phase 1 plan item: "Geofence enforced in `action_node`, plus PX4's own geofence
  params". The PX4 part is not done.

## Verification

- `45370ed`: "Takeoff, hold, NavigateTo and RTL now work end to end through the action
  layer, in both the default world and search_and_rescue" (Fedora VM).
- GPU VM re-check (`REBUILD_PLAN.md`, 2026-11-16): takeoff to 5 m; `NavigateTo`
  (3, 4, 5) succeeded at 0.47 m, inside the 0.5 m radius; RTL accepted; no failsafes.
- Paper captures (`PAPER_RESULTS.md`): through this layer the drone hovered
  0.002-0.31 m from the planned spot, heading within 0.33 deg. `capture.py` records
  these as `px4_offset_from_plan_m` and `px4_heading_error_deg`, i.e. PX4's own estimate
  against the plan; they do not check the estimate against Gazebo's true pose (which
  `scripts/capture_scenes.sh` saves separately as `eval_true_pose.txt`).
- Unit tests in `src/agentic_uav/test/test_offboard.py` (with a fake PX4):
  `test_takeoff_then_navigate`, `test_navigate_rejected_on_ground_and_outside_geofence`,
  `test_external_takeover_aborts_goal`, `test_rtl_hands_off_to_px4`,
  `test_start_times_out_if_px4_refuses`, `test_navigate_with_heading_waits_until_turned`.

## History

- 2026-11-03 (`e345770`): state machine, `action_node`, `NavigateTo`, `FlightCommand`
  and telemetry added in the rebuild skeleton.
- 2026-11-03 (`45370ed`): first flight in SITL; navigating during takeoff returns
  "Still taking off; wait for controller_state HOLDING".
- 2026-11-15 (`72bca1f`): goals with a heading wait until the heading is within
  0.15 rad; `FlightTelemetry.last_event` added; on `EXTERNAL` the node names PX4's new
  mode.
