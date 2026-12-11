# ADR-0013: Perception builds a probabilistic scene graph from sensor data only (camera, depth, PX4 pose)

- **Status:** Accepted, amended 2026-11-15 (frames skipped while the yaw rate is above `max_yaw_rate`; pose captured when the frame arrives) and 2026-11-16 (size-aware association gate)
- **Date:** 2026-11-03
- **Related:** ADR-0002 (ground rule: no simulator ground truth), ADR-0003 (perception is one of the five layers), ADR-0008 (the camera pitch patched in the sim must equal `camera.mount_pitch`), ADR-0011 (PX4 heading errors rotate every placed object), ADR-0012 (NED/ENU and FRD/FLU conversions used here), ADR-0014 (detectors that feed this graph), ADR-0018 (mission sighting log that remembers objects the graph forgets), ADR-0021 (the geometry and tracking code is ROS-free and unit-tested)
- **Evidence:** `8786d3f` (v0 origin of the tracker), `c67057b` (archived v0 with `GazeboWorldMonitor`), `e345770`, `524ee48`, `72bca1f`, `53fd452`, `dac9bcf`; `src/agentic_uav/agentic_uav/perception/perception_node.py`, `src/agentic_uav/agentic_uav/perception/camera_model.py`, `src/agentic_uav/agentic_uav/perception/scene_graph_builder.py`, `src/agentic_uav/agentic_uav/perception/motion.py`, `src/agentic_uav_bringup/config/params.yaml` (`perception_node`), `src/agentic_uav_interfaces/msg/ProbabilisticSceneGraph.msg`, `src/agentic_uav/test/test_perception.py`, `src/agentic_uav/test/test_motion.py`, `docs/REBUILD_PLAN.md` (Phase 2, "Status (2026-11-16)")

## Context

Terms: PX4 is the autopilot. SITL (software-in-the-loop) runs PX4 against the Gazebo
simulator. RGB-D means a colour (RGB) camera plus a depth image. ENU (East-North-Up) is
the ROS map frame; NED (North-East-Down) is PX4's frame. FLU (Forward-Left-Up) and FRD
(Forward-Right-Down) are the matching body frames. SDF is Gazebo's world file format.
LLM means large language model.

The reasoning layer needs to know what is around the drone and where. The v0 prototype
did not measure this. In the archived v0 snapshot (branch `archive/v0`, `c67057b`),
`GazeboWorldMonitor` polled Gazebo for model poses (`gz topic` pose info, with
`gz model` as a fallback) and gave each model a label from its name (`survivor`,
`fire`, `landing`, ...). `update_world_entity` then put those poses straight into the
scene graph with high confidence (log-odds 4.0). v0 also used a fixed fallback depth
(4.0 m or 5.0 m) when the depth image had no valid value. `docs/REBUILD_PLAN.md`
deletes this ("ground-truth perception") and sets the rule for the rebuild: "no layer
may read simulator ground truth or fake an outcome".

The x500_depth camera in the sim is patched to look 45° down (ADR-0008). So an object's
map position must come from the depth image, the camera's mounting on the body, and
PX4's estimate of the drone's position and attitude.

## Decision

`perception_node` turns sensor data into a `ProbabilisticSceneGraph` on
`/perception/scene_graph` (frame `map`, ENU). Its inputs are only `/camera/image`,
`/camera/depth`, both `camera_info` topics, `/fmu/out/vehicle_local_position` and
`/fmu/out/vehicle_attitude`. A timer runs at `rate_hz: 5.0`. Each new RGB frame is
used at most once.

1. **Pose per frame.** When an RGB frame arrives, the node stores it with the latest
   depth image, PX4 position (only if `xy_valid` and `z_valid`), attitude quaternion,
   and yaw rate. `camera_pose_world` builds the camera pose in ENU from three parts:
   the PX4 NED position and FRD-to-NED quaternion, the mount offset
   `camera.mount_xyz: [0.132, 0.0, 0.261]` (FLU, m), and the mount pitch
   `camera.mount_pitch: 0.785` rad.
2. **Skip frames during turns.** If the yaw rate is above `max_yaw_rate: 0.15` rad/s,
   the frame is not used. The graph is published unchanged: no updates and no decay.
   `YawRateEstimator` measures the rate across a window of at least 0.3 s (samples kept
   2 s), not between consecutive PX4 samples.
3. **Depth inside the box.** `bbox_point` maps the RGB bounding box onto the depth
   image through normalised image coordinates (the two sensors differ in resolution
   and field of view). It back-projects every valid depth pixel (finite, > 0.1 m) and
   takes the median on each axis. A detection with no valid depth is dropped. Its
   position is never guessed.
4. **Association.** A detection is matched to the nearest existing track with the same
   label. The match must fall within `association_gate`: the base gate (2.5 m) or the
   mean horizontal extent of the two boxes plus 0.5 m, whichever is larger. A matched
   track's position is smoothed with an exponential moving average (alpha 0.3). An
   unmatched detection starts a new track.
5. **Existence as log-odds.** A new track starts at the detector confidence, clipped to
   [0.05, 0.95]. A hit adds ln(0.85/0.1); a miss adds ln(0.15/0.9). Log-odds are clipped
   to [-5, 5]. A node is `state:confirmed` when its probability is > 0.7 and
   `state:tentative` otherwise. A track is deleted when its probability is < 0.15 or it
   has missed more than 15 frames in a row.
6. **Uncertainty and attributes.** The covariance grows with depth: sigma_xy = 0.1·d,
   sigma_z = 0.05·d^1.8. Each node carries `detector:<source>` (ADR-0014). Some labels
   get fixed attribute tags: `survivor` gets `priority:high` and `action:assist`.
7. **Relation edges** between node pairs: `near` (closer than 6 m, probability
   exp(-d²/18)); `threatens` (fire_hazard to survivor, probability clip(1 - d/12,
   0.1, 1)); `blocking_path` (debris and landing_zone, 0.85 if closer than 3 m,
   else 0.4).

The tracker (steps 4-7) is the v0 `scene_graph_builder.py` with the ground-truth
injection removed and measured points required. The REBUILD_PLAN "salvaged" table
records this.

## Alternatives considered

- **Read model poses from Gazebo and label by model name (v0 `GazeboWorldMonitor`,
  `update_world_entity`).** Deleted in `e345770`. It breaks the ground rule (ADR-0002).
- **Fixed fallback depth when depth is missing (v0: 4.0 m / 5.0 m).** Removed in
  `524ee48` ("removed the hard-coded fallback depths"). Such detections are now dropped.
- **One depth value at the box centre (v0 back-projected the box centre at the median
  depth).** Replaced by the per-axis median of all back-projected pixels. The
  `bbox_point` docstring gives the reason: for a ground pad seen at a slant, the
  median stays on the object, and the box centre does not.
- **Camera pose from body rotation only, no mount offset or pitch (v0, and the rebuild
  skeleton, which used an identity pose and said positions were "NOT valid").**
  Replaced by `camera_pose_world` in `524ee48`.
- **Latest pose at tick time, no motion check (`524ee48`).** Its docstring said the
  error "grows with fast turns". Replaced in `72bca1f`: the pose is snapshotted when
  the frame arrives, and frames taken mid-turn are skipped.
- **Yaw rate from consecutive samples.** Rejected in `motion.py`: about 10 ms apart,
  milliradians of estimator noise look like 0.1-0.5 rad/s turns.
- **Fixed 2.5 m association gate.** Replaced in `53fd452`. The 3 m landing pad, seen
  from different angles, was placed up to 2.7 m apart and split into about 7 tracks.
- Not evaluated: matching image and pose by message timestamp instead of "latest pose
  at frame arrival". The record does not show this option being tried.

## Consequences

### Positive

- Every node comes from a measured depth and PX4's own estimate. No layer reads
  Gazebo state at runtime.
- Nodes carry their uncertainty (`existence_prob`, covariance) and the detector that
  produced them, so the LLM prompt can say "trust only nodes marked state:confirmed".
- All geometry and tracking code is plain Python and tested without ROS.

### Negative and risks

- Placement depends on PX4's heading. In Phase 3 run 3, PX4 heading drift rotated
  every seen object by 22-37° and put the survivor 4.5 m from its SDF position. This
  was fixed in the PX4 parameters, not here (ADR-0011).
- Depth hits an object's near surface, and objects cut by the image edge are placed
  at their visible part. Measured: the fire was placed 1.3-1.5 m off, and the
  landing pad 1.7 m off when seen 50° off-axis.
- A miss is counted on every processed frame where a track is not matched. There is no
  field-of-view check, so objects drop out soon after leaving the view. The mission
  sighting log (`dac9bcf`, ADR-0018) keeps confirmed sightings "when out of view" for
  this reason.
  Derived from the constants (not measured): from the log-odds ceiling of 5, four
  misses in a row bring the probability below 0.15. So the "more than 15 misses" rule
  never decides a deletion.
- Derived from the constants: a detection with confidence above 0.7 is
  `state:confirmed` on its first frame.
- Association is by label. If two detectors give one object different labels
  (`survivor` from colour, `person` from YOLO), it becomes two tracks (ADR-0014).
- `blocking_path` needs a `debris` label. No current detector produces one (debris is
  not detected).
- `camera.mount_pitch` must be kept equal to `CAMERA_PITCH_RAD` in `compose.yaml` by
  hand.

### Follow-ups

- `docs/REBUILD_PLAN.md` (order of work, step 3): re-measure whether `max_yaw_rate`
  and the other Fedora-VM workarounds are still needed on the GPU VM. The record shows
  this has not been done.
- The plan notes that a few degrees of heading-dependent offset may remain.

## Verification

- Unit tests in `src/agentic_uav/test/test_perception.py`: pitched optical axis hits
  the ground 5 m ahead; mount offset and heading rotate with the body; RGB box mapped
  onto the depth image; a slanted ground pad stays on the ground (< 0.5 m); a detection
  is placed at its true position (< 1 mm), confirmed, and deleted after 20 empty
  frames; a detection without depth is dropped; the gate grows with object size (pad
  3.7 m, person 2.5 m).
- `src/agentic_uav/test/test_motion.py`: hover noise of 3 mrad reads below 0.05 rad/s;
  a 0.5 rad/s turn across ±π is measured within 0.01; no rate until the window fills.
- SITL, Phase 2 acceptance (hover at (3, 4, 5)): survivor placed 0.3-0.5 m from its SDF
  position on the Fedora VM (`524ee48`). On the GPU VM it was 0.33 m on 2026-11-16, and
  0.18 m after the heading fix (`docs/REBUILD_PLAN.md`).
- Not yet verified: the benefit of the yaw-rate gate on its own. The record has no
  before/after measurement.

## History

- 2026-11-01 (`8786d3f`): v0 tracker with log-odds, covariance, edges and fixed
  fallback depths.
- 2026-11-03 (`c67057b`): archived v0 snapshot; by then `GazeboWorldMonitor` and
  `update_world_entity` fed Gazebo ground truth into the tracker.
- 2026-11-03 (`e345770`): rebuild keeps the tracker and removes ground-truth injection.
- 2026-11-03 (`524ee48`): camera pose from PX4 pose and mount; median depth point;
  detections without depth dropped.
- 2026-11-15 (`72bca1f`): pose captured when the frame arrives; frames skipped above
  0.15 rad/s yaw rate.
- 2026-11-16 (`53fd452`): size-aware association gate.
