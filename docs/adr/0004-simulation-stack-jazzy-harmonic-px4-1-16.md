# ADR-0004: Simulate with ROS 2 Jazzy, Gazebo Harmonic and PX4 SITL v1.16 (`gz_x500_depth`), connected by uXRCE-DDS with `px4_msgs` pinned to `release/1.16`

- **Status:** Accepted, amended 2026-11-30 (bridge topic names follow `PX4_GZ_WORLD`)
- **Date:** 2026-11-03
- **Related:** ADR-0002 (the rebuild replaced the v0 stack), ADR-0005 (the two images that hold this stack), ADR-0006 (same stack moved from aarch64 to x86_64), ADR-0007 (how the Gazebo server is started and rendered), ADR-0008 (camera patch on the `x500_depth` model), ADR-0009 (the action layer talks to PX4 through these topics), ADR-0010 (PX4 parameters set after startup), ADR-0012 (PX4 uses NED, the rest of the stack ENU), ADR-0022 (the paper used an older stack)
- **Evidence:** `e345770`, `45370ed`, `524ee48`, `c941abc`; `docker/sim.Dockerfile`, `docker/agent.Dockerfile`, `docker/sim_entrypoint.sh`, `src/agentic_uav_bringup/config/params.yaml`, `src/agentic_uav_bringup/config/gz_bridge.yaml`, `src/agentic_uav_bringup/launch/agent.launch.py`, `src/agentic_uav/agentic_uav/action/action_node.py`, `src/agentic_uav_bringup/worlds/search_and_rescue.sdf`, `docs/REBUILD_PLAN.md` ("Target stack")

## Context

Terms used here: ROS 2 is the Robot Operating System, version 2. PX4 is an open-source
flight controller (autopilot). SITL means software-in-the-loop: the real PX4 code runs
on a computer against a simulated vehicle. Gazebo is the 3D physics and sensor
simulator. DDS (Data Distribution Service) is the messaging layer under ROS 2, and
uXRCE-DDS (Micro XRCE-DDS) is the small bridge PX4 uses to publish its internal topics
to ROS 2. RGB-D means a colour camera plus a depth image.

The v0 prototype (branch `archive/v0`, commit `c67057b`) ran in one container built on
`ros:humble` (ROS 2 Humble, Ubuntu 22.04). It added Gazebo Harmonic from the OSRF (Open
Source Robotics Foundation) package repository, with a fallback between two bridge
package names (`ros-humble-ros-gzharmonic || ros-humble-ros-gz`). Its action node
published to three places at once: PX4 (`/fmu/in/trajectory_setpoint`), MAVROS (a
MAVLink-to-ROS bridge, `/mavros/setpoint_position/local`) and Gazebo's velocity input
(`/model/agentic_uav/cmd_vel`). A separate script, `src/ros_to_gz_relay.py`, also
published velocity commands straight to Gazebo and moved models with `gz service`
calls. `docs/REBUILD_PLAN.md` lists that relay as deleted because it was a "competing
controller + survivor teleporting".

The rebuild (ADR-0002) needed a real autopilot in the loop, one control path into it
(ADR-0009), and a camera with depth so perception could place objects from sensor data
only (ADR-0013).

## Decision

The simulation and autopilot stack is fixed to these versions:

| Part | Choice | Where it is set |
|------|--------|-----------------|
| Container OS | Ubuntu 24.04 (Noble) | `FROM ubuntu:24.04` in `docker/sim.Dockerfile`; `ros:jazzy` in `docker/agent.Dockerfile` |
| ROS 2 | Jazzy | `docker/agent.Dockerfile` |
| Simulator | Gazebo Harmonic, installed by PX4's `Tools/setup/ubuntu.sh --no-nuttx` | `docker/sim.Dockerfile` |
| Autopilot | PX4-Autopilot tag `v1.16.0` (`ARG PX4_TAG`), built with `make px4_sitl` | `docker/sim.Dockerfile` |
| Airframe | `gz_x500_depth` (`PX4_SIM_MODEL`): x500 quadrotor with an RGB-D camera | `compose.yaml` |
| PX4 to ROS 2 | Micro XRCE-DDS Agent tag `v2.4.3`, run as `MicroXRCEAgent udp4 -p 8888` | `docker/sim.Dockerfile`, `docker/sim_entrypoint.sh` |
| PX4 messages | `px4_msgs` branch `release/1.16` (`ARG PX4_MSGS_BRANCH`), built into the underlay `/opt/px4_ws` | `docker/agent.Dockerfile` |
| Camera to ROS 2 | `ros_gz_bridge` `parameter_bridge` over gz-transport | `gz_bridge.yaml`, `agent.launch.py` |

Supporting rules:

- `px4_msgs` must match the PX4 version in the sim image. The Dockerfile comment says:
  "px4_msgs must match the PX4 version running in the sim container." The image tags
  carry the versions: `agentic-uav/sim:px4-1.16` and `agentic-uav/agent:jazzy`.
- The PX4 output topic names are ROS parameters, not constants, because "PX4 versions
  some topic names" (comment in `params.yaml`). The status topic is `/fmu/out/vehicle_status_v1` (default in `action_node.py` and in
  `params.yaml` key `px4.status_topic`). Local position (`/fmu/out/vehicle_local_position`),
  battery (`/fmu/out/battery_status`) and attitude (`/fmu/out/vehicle_attitude`) are not
  versioned. Commands go to `/fmu/in/offboard_control_mode`, `/fmu/in/trajectory_setpoint`
  and `/fmu/in/vehicle_command`; these input topics are fixed strings in
  `action_node.py`, not parameters.
- Gazebo camera topics carry the world name and the model instance, for example
  `/world/search_and_rescue/model/x500_depth_0/link/camera_link/sensor/IMX214/image`.
  Depth comes from `/depth_camera` and its intrinsics from `/camera_info`. Since `c941abc`
  the launch file rewrites `/world/search_and_rescue/` to the world in `PX4_GZ_WORLD`.
- Our world files contain only the environment. PX4 spawns the vehicle. The world's
  system plugins "mirror PX4's `Tools/simulation/gz/worlds/default.sdf`; diff against it
  when bumping the PX4 version" (comment in `search_and_rescue.sdf`). The sensors plugin
  uses the `ogre2` render engine.
- The shallow PX4 clone drops the NuttX version tag that PX4's version header needs. The
  sim image adds a placeholder tag `nuttx-0.0.0`; SITL does not use NuttX (`45370ed`).

Reasons given in the record: Jazzy is "supported until May 2029", and Gazebo Harmonic
is "the official pairing for Jazzy" (`docs/REBUILD_PLAN.md`). The record does not state
why PX4 `v1.16.0` was chosen over other releases; the plan calls it the "default pin".

## Alternatives considered

- **Keep the v0 stack (ROS 2 Humble + Gazebo Harmonic, one container, relay control).**
  Replaced in `e345770`. The relay sent its own commands and teleported the survivor,
  which breaks the ground rule (ADR-0002). Humble with Harmonic also needed the extra
  OSRF repository and a package-name fallback, while Jazzy and Harmonic are an official
  pair.
- **Several control paths (PX4 setpoints, MAVROS setpoints, Gazebo `cmd_vel` velocity
  commands, `gz` CLI calls).** Used in v0. Replaced by uXRCE-DDS and `px4_msgs` only, so that one node owns control (ADR-0009).
- **The paper's versions (PX4 1.14.3, ROS 2 Humble).** Not adopted when the paper
  reproduction started on 2026-11-23. `docs/PAPER_REPRODUCTION.md` lists the difference
  as "newer; report it".
- Not evaluated: the record shows no comparison with other simulators or other
  autopilots, and no comparison of PX4 releases.

## Consequences

### Positive

- One autopilot path. Every flight command goes through real PX4 code and its
  failsafes.
- Versions are pinned at build time (PX4 tag, XRCE agent tag, `px4_msgs` branch), so a
  rebuild gives the same stack.
- The same pins built and flew on aarch64 (Fedora VM, `45370ed`) and on x86_64 (remote
  VM, `dbedd45`). The sim Dockerfile header says "amd64 or arm64".
- `gz_x500_depth` gives an RGB-D camera without a custom vehicle model.

### Negative and risks

- PX4 is built from source in the image. The run guide warns that "The PX4 build and
  the model download (~9 GB) take a while".
- Upgrading PX4 touches several places at once: `PX4_TAG`, `PX4_MSGS_BRANCH`, the
  versioned topic names, the world plugin list, and the heading calibration
  (`EKF2_MAG_DECL` comment in `compose.yaml`: "Re-check if the world or PX4 version
  changes"; see ADR-0011).
- Gazebo topic names are hard-coded in `gz_bridge.yaml` for `search_and_rescue` and
  patched by string replacement for other worlds.
- The reproduction runs on a newer stack than the paper. This must be reported with the
  results (ADR-0022).

### Follow-ups

- `docs/REBUILD_PLAN.md` still lists four "Open items to verify on the VM" (PX4 tag on
  aarch64, versioned topic names, camera topic names, mounted world pickup), and Phase 0
  is still headed "needs verification on the VM". Later commits show these working
  (Phase 1 and 2 flown), but the plan text was not updated.

## Verification

- `45370ed` (2026-11-03): takeoff, hold, `NavigateTo` and RTL (return to launch) "work end
  to end through the action layer, in both the default world and search_and_rescue" on
  the Fedora VM.
- `dbedd45` (2026-11-16), remote VM: takeoff to 5 m, `NavigateTo` (3, 4, 5) reached at
  0.47 m, RTL accepted, no failsafes. Survivor placed 0.33 m from its SDF (Simulation
  Description Format) position.
- `docs/PAPER_RESULTS.md`: the capture step flew through this stack and hovered
  0.002-0.31 m from the planned spot, heading within 0.33 deg.
- Unit tests do not cover this decision: they are plain Python without ROS or a
  simulator. `src/agentic_uav/test/test_frames.py` covers the conversions between PX4's
  NED frame (north-east-down) and the ENU frame (east-north-up) used by the rest of the
  stack.

## History

- 2026-11-03 (`e345770`): stack chosen and pinned in the rebuild skeleton.
- 2026-11-03 (`45370ed`): NuttX placeholder tag so the shallow clone builds.
- 2026-11-03 (`524ee48`): depth `camera_info` bridged.
- 2026-11-30 (`c941abc`): bridge topics follow `PX4_GZ_WORLD` (for the `hajj_sar` world).
