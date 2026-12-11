# ADR-0008: Patch the `x500_depth` camera at sim start: pitched 45 degrees down, RGB 640x360 at 10 Hz, regenerated from pristine `.orig` copies

- **Status:** Accepted
- **Date:** 2026-11-03
- **Related:** ADR-0004 (PX4's `gz_x500_depth` airframe and its OakD-Lite camera come from the simulation stack), ADR-0005 (values are set as Compose environment variables), ADR-0006 (the move to the GPU VM planned to re-measure this workaround), ADR-0007 (how the patched camera is rendered), ADR-0012 (camera and optical frames used with the pitch), ADR-0013 (perception projects detections with the same pitch), ADR-0022 (scene layout assumes this camera), ADR-0023 (captures are taken with this camera)
- **Evidence:** `524ee48` (introduced), `dde7834` and `23c9336` (camera rate on the GPU VM), `53fd452` (prompt fix for the blind spot below the vehicle), `56b1a0b`, `8952487` (paper scenes and captures that depend on it); `docker/sim_entrypoint.sh`, `compose.yaml` (`CAMERA_*`), `src/agentic_uav_bringup/config/params.yaml` (`camera.mount_pitch`, `camera.mount_xyz`), `src/agentic_uav/agentic_uav/perception/perception_node.py`, `src/agentic_uav/agentic_uav/perception/camera_model.py`, `src/agentic_uav/agentic_uav/experiment/scenes.py`, `src/agentic_uav/agentic_uav/experiment/capture.py`, `src/agentic_uav/agentic_uav/reasoning/prompts.py`, `docs/REBUILD_PLAN.md` (Phase 2, "Move to the remote GPU VM")

## Context

Terms: PX4 is the autopilot. SITL (software-in-the-loop) runs PX4 against a simulated
vehicle. Gazebo is the simulator. SDF (Simulation Description Format) is Gazebo's XML
file format for models and worlds. RGB-D means a colour image plus a depth image. A
camera's pitch is its tilt up or down; here a positive pitch tilts it down (SDF pose
convention, as written in `camera_model.py`). VM means virtual machine. LLM means large
language model. YOLO is the neural-network object detector used for people.

The simulated vehicle is PX4's stock `gz_x500_depth` model: an x500 quadrotor with an
OakD-Lite RGB-D camera. PX4 spawns it from model files inside the sim image
(`/opt/PX4-Autopilot/Tools/simulation/gz/models`), not from this repository. The world
files here hold only the environment (`hajj_sar.sdf` header comment).

Two properties of the stock model did not fit the project:

- **The camera looked straight ahead.** The stock mount pose in `x500_depth/model.sdf`
  is `.12 .03 .242 0 0 0` (no pitch). The search-and-rescue task needs to see people and
  objects on the ground. The Compose comment states the aim: "pitch it down so it sees
  the ground below".
- **The image was large and fast.** The stock OakD-Lite RGB stream is 1920x1080 at
  30 Hz (the values the patch replaces). In Phase 2 the stack ran on a Fedora VM with
  about 4.8 GB of RAM and no usable GPU (`REBUILD_PLAN.md`). The Compose comment states
  the second aim: "render RGB smaller/slower to save CPU and memory".

The perception layer turns pixels and depth into map positions. It needs the exact
camera mount and pitch to do that (`camera_pose_world` in `camera_model.py`). So
whatever pitch the simulator uses, perception must use the same value.

## Decision

`docker/sim_entrypoint.sh` patches the two PX4 model files every time the `sim`
container starts, before Gazebo loads them:

- On first start it copies each file to a pristine backup:
  `x500_depth/model.sdf.orig` and `OakD-Lite/model.sdf.orig`. It never overwrites an
  existing `.orig`.
- It then regenerates each working file from its `.orig` with `sed`, so restarts do not
  stack edits (comment: "Patched from pristine copies so restarts don't stack edits").
  - `x500_depth/model.sdf`: the camera pose `.12 .03 .242 0 0 0` becomes
    `.12 .03 .242 0 ${CAMERA_PITCH_RAD} 0`.
  - `OakD-Lite/model.sdf`: `<width>1920</width>` becomes `${CAMERA_WIDTH}`,
    `<height>1080</height>` becomes `${CAMERA_HEIGHT}`, and every
    `<update_rate>30</update_rate>` in the file becomes `${CAMERA_RATE_HZ}` (the `sed`
    uses the `g` flag).
- It checks with `grep` that the new pose is present. If not, it prints
  `WARNING: camera mount pose not found ... pitch not applied` and continues.
- It logs one line: `camera pitch <rad> rad, RGB <w>x<h> @ <rate> Hz`.

The values live in `compose.yaml` (`sim` service):

| Variable | Value | Meaning |
|---|---|---|
| `CAMERA_PITCH_RAD` | `0.785` | 45 degrees down |
| `CAMERA_WIDTH` | `640` | RGB width, pixels |
| `CAMERA_HEIGHT` | `360` | RGB height, pixels |
| `CAMERA_RATE_HZ` | `10` | sensor update rate |

If a variable is unset, the script falls back to the stock value (pitch `0`,
`1920`x`1080`, `30` Hz).

The same pitch must be used everywhere the camera geometry is modelled. The Compose
comment says: "Keep CAMERA_PITCH_RAD equal to perception_node camera.mount_pitch in
params.yaml." Current copies of the value:

- `params.yaml`: `camera.mount_pitch: 0.785`, `camera.mount_xyz: [0.132, 0.0, 0.261]`
  (the node defaults in `perception_node.py` are the same).
- `capture.py`: `--mount-pitch` default `0.785`, `--mount-xyz` default
  `0.132 0.0 0.261`, with the comment "Must match perception_node camera.mount_* in
  params.yaml and CAMERA_PITCH_RAD in compose.yaml".
- `scenes.py` `SceneConfig`: `image_size (640, 360)`, `hfov_deg 69.0`,
  `camera_pitch 0.785`, `camera_mount (0.132, 0.261)`.
- `analyse.py`: the LLM prompt says "pixel boxes in a 640x360 image", and the warm-up
  frame is 360x640.
- `prompts.py` tells the LLM: "One forward camera pitched 45 degrees down, about 70
  degrees wide ... cannot see straight down".

The record does not state how `camera.mount_xyz` `[0.132, 0.0, 0.261]` was derived from
the SDF mount pose `.12 .03 .242`.

## Alternatives considered

- **Use the stock model unchanged** (forward-looking, 1920x1080 at 30 Hz). Rejected by
  the two aims in the Compose comment: see the ground, and save CPU and memory on the
  4.8 GB Fedora VM.
- **v0's simulated gimbal.** The v0 prototype (branch `archive/v0`) had a
  `camera_gimbal_track` tool. It only stored a number (`ToolActuators.gimbal_pitch`,
  default -45 degrees) and moved no simulated camera. v0's projection
  (`scene_graph_builder.transform_camera_to_world`) assumed the camera axis was aligned
  with the body. The rebuild deleted `tool_actuators.py` (`e345770`).
- **Lower the camera resolution and rate "in the world".** The Phase 0 risk note in
  `REBUILD_PLAN.md` suggested this. The camera is defined in PX4's model files, not in
  the world SDF, so the patch edits the model files instead.
- **Edit the model files in place without backups.** The `.orig` scheme exists because
  repeated in-place `sed` edits would stack on restart (script comment).
- Not evaluated: keeping a modified copy of the model in this repository, patching the
  model at image build time in `docker/sim.Dockerfile`, or a movable gimbal model. The
  record does not show these being considered. Likely reason for start-time patching
  (inferred): the entrypoint is mounted from the repo (`compose.yaml`: "Mounted so
  entrypoint changes apply without rebuilding the image"), and the values come from
  environment variables, so changes need only a container restart.

## Consequences

### Positive

- The camera sees the ground ahead. From 5 m altitude it covers ground roughly 2-11 m
  ahead (`prompts.py`). In the paper scenes, the centre ray meets the ground `altitude`
  metres ahead of the vehicle (`scenes.py`).
- Smaller frames let the Fedora VM run the camera at all. On the GPU VM the camera
  reached 9.9 Hz of the 10 Hz target (`23c9336`).
- Restarts are idempotent: the working files always come from the stock `.orig`.
- The values sit in one Compose block, beside the PX4 parameters.

### Negative and risks

- **The camera cannot see straight down.** This contributed to a real failure. In
  Phase 3 run 1 the scan tool wrongly marked every object unconfirmed, so the LLM
  re-scanned from above the survivor, "where the camera cannot see it", and reported
  failure (`REBUILD_PLAN.md`). Among the fixes in `53fd452`, the prompt now tells the LLM
  that a target below the vehicle is out of camera view (the scan bug was fixed in the
  same commit).
- **The pitch is copied, not shared.** The value `0.785` appears in `compose.yaml`,
  `params.yaml`, the `perception_node.py` default, the `capture.py` default and
  `scenes.py`. The image size appears in `compose.yaml`, `scenes.py` and `analyse.py`. No
  check compares them with `compose.yaml` at run time. A mismatch would place every
  detection in the wrong spot without any error (inferred from the projection code).
- **The patch depends on exact stock text.** If a new PX4 version changes the pose
  string, the pitch is not applied. The script only prints a warning and keeps running.
  The resolution and rate `sed` patterns have no such check.
- **Low resolution may limit detection range.** `PAPER_REPRODUCTION.md` notes "may
  raise resolution for YOLO at range" (YOLO is the person detector). The paper used a RealSense D455 at 30 Hz; this
  is a reported difference.
- The `update_rate` replacement applies to every `<update_rate>30</update_rate>` in the
  OakD-Lite file. The record does not say which sensors in that file this covers.

### Follow-ups

- `REBUILD_PLAN.md` (GPU VM table): keep 640x360 at 10 Hz at first, measure, then use a
  larger camera "if the VM keeps up". Step 3 of the order of work asks to re-measure
  "small camera" among the VM-stall workarounds. No re-measurement is recorded yet.
- `PAPER_REPRODUCTION.md`: "may raise resolution for YOLO at range".
- Re-check the `sed` patterns when the PX4 version changes.

## Verification

- Phase 2 in SITL (`524ee48`): hovering at (3, 4, 5), the survivor was placed 0.3-0.5 m
  from its SDF position. This uses the patched pitch in both the simulator and
  perception.
- After the heading fix (ADR-0011, `a0162ed`), the Phase 2 re-check placed the survivor
  0.18 m from its SDF position.
- Camera rate: Fedora VM 2-3 Hz (`RUN_GUIDE.md`, `REBUILD_PLAN.md`); GPU VM with the
  server on llvmpipe (software, CPU) rendering about 4.5 Hz of 10 Hz (`dde7834`,
  `REBUILD_PLAN.md`); GPU VM with GPU rendering 9.9 Hz. The 9.9 Hz figure is recorded
  only in the subject line of `23c9336`; the status text in `REBUILD_PLAN.md` still says
  "GPU rendering not yet confirmed".
- Paper scenes: scene 1 was captured with all people in frame (`PAPER_REPRODUCTION.md`
  status). All 44 scenes were captured and analysed (`PAPER_RESULTS.md`).
- Unit tests:
  - `src/agentic_uav/test/test_perception.py`:
    `test_optical_axis_hits_ground_ahead_of_pitched_camera` (45-degree pitch, 5 m up:
    the centre ray hits the ground 5 m ahead) and
    `test_heading_and_mount_offset_rotate_with_body`.
  - `src/agentic_uav/test/test_experiment.py`: `test_whole_bodies_are_in_the_camera_view`
    and `test_generator_projection_matches_camera_model`. Both use 640x360, about
    69 degrees of horizontal field of view and a pitch of 0.785, and check `scenes.py`
    against the perception camera model.
- Not yet verified: no test checks that the `compose.yaml` values match the copies in
  Python and `params.yaml`.
