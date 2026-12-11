# ADR-0011: Estimate heading with heading-only magnetometer fusion (`EKF2_MAG_TYPE=1`) and a fixed declination calibrated to 8.0 degrees

- **Status:** Accepted. (A same-day first attempt, declination 14.6 degrees alone in `62022d9`, was based on a wrong diagnosis and was replaced the same day by this decision in `c81d557`; see History.)
- **Date:** 2026-11-22
- **Related:** ADR-0002 (ground rule: no ground truth at run time), ADR-0008 (the camera whose detections the heading rotates), ADR-0010 (how the parameters reach PX4), ADR-0012 (heading conversion between NED and ENU), ADR-0013 (perception places objects with PX4's pose), ADR-0017 (missions are scored by final position, not the agent's success flag), ADR-0026 (the Hajj world keeps the same location so the calibration holds)
- **Evidence:** `62022d9` (first attempt, declination 14.6), `c81d557` (this decision), `a0162ed` (verification after a fresh boot), `c941abc` (Hajj world at the same location); `compose.yaml` (`PX4_PARAM_EKF2_*` and comments), `docs/REBUILD_PLAN.md` (Phase 3 run 3 and Phase 2 notes), `src/agentic_uav_bringup/worlds/search_and_rescue.sdf` and `hajj_sar.sdf` (`<magnetic_field>`, `<spherical_coordinates>`), `src/agentic_uav/agentic_uav/perception/camera_model.py`

## Context

Terms: PX4 is the autopilot; SITL (software-in-the-loop) runs it against a simulated
vehicle. EKF2 is PX4's state estimator (an extended Kalman filter) that combines the
sensors into position and attitude. *Heading* or *yaw* is the direction the vehicle
nose points. A *magnetometer* measures the magnetic field (a compass). *Magnetic
declination* is the angle between magnetic north and true north. *Ground truth* is the
simulator's exact state; the project's ground rule forbids any layer from reading it at
run time (ADR-0002). SDF (Simulation Description Format) is Gazebo's world file format;
an object's "SDF position" is where the world file places it. NED and ENU are the
coordinate conventions of PX4 and ROS (ADR-0012).

Perception places every detected object using PX4's estimated pose (ADR-0013). A heading
error rotates every placed object about the vehicle.

**The failure.** Phase 3 run 3 (`REBUILD_PLAN.md`) took four steps and reported
success. It was a false positive. Perception had placed the survivor at (5.2, 7.6),
4.5 m from its SDF position (8, 4). Every object seen in the scan was rotated 22-37
degrees anticlockwise about the vehicle. Phase 2 had already measured a 3.6-degree yaw
error early on.

**The first hypothesis (wrong).** Commit `62022d9` compared PX4's heading with Gazebo's
true yaw at two headings about 115 degrees apart. PX4 read +10.7 and +11.7 degrees off,
which looked like a constant offset. PX4's geographic lookup used 3.4 degrees, the
declination of real Zurich (the world's location). The world's `<magnetic_field>`
(`6e-06 2.3e-05 ...`) points atan2(6, 23) = 14.6 degrees east of north. So `62022d9` set
`EKF2_DECL_TYPE=0` and `EKF2_MAG_DECL=14.6`. Its own notes said 15-20 degrees of
rotation remained unexplained.

**The real cause.** Commit `c81d557` states that the first diagnosis was wrong:
"setting the declination alone changed nothing" (`REBUILD_PLAN.md`). Measured against
Gazebo's true yaw, PX4's heading with the default 3D magnetometer fusion **drifted**
about 0.15 deg/s (about 9 deg/min) while hovering. PX4 reported a steady heading while
the vehicle physically turned. The error therefore grew with time since boot: 3.6
degrees early in Phase 2, about 30 degrees in run 3.

## Decision

PX4 fuses the magnetometer for heading only, and uses a fixed, calibrated declination.
The values are set in `compose.yaml` and applied after startup (ADR-0010):

| Parameter | Value | Meaning (from the `compose.yaml` comments) |
|---|---|---|
| `EKF2_MAG_TYPE` | `1` | heading-only magnetometer fusion, instead of the default 3D fusion |
| `EKF2_DECL_TYPE` | `0` | "use this value, no geo lookup, don't overwrite it" |
| `EKF2_MAG_DECL` | `8.0` | declination in degrees, calibrated once against Gazebo's true yaw |

How 8.0 was found: with heading-only fusion and 14.6 degrees, PX4's heading held at
-6.2 to -7.4 degrees error over a minute (`c81d557`). The compose comment records it as
"with 14.6 deg the heading read 6.6 deg high, so 14.6 - 6.6 = 8.0". The record does not
define the sign of the "error" figures or say how 6.6 was taken from the -6.2 to -7.4
range. The value 8.0 is the declination of the *simulated* magnetometer, not of real
Zurich.

Ground truth is used for this one-off calibration and for diagnosis only. No layer reads
it at run time (`c81d557`: "Ground truth is used for this calibration only, never at
runtime").

## Alternatives considered

- **PX4 defaults** (3D magnetometer fusion, declination from the geographic lookup,
  3.4 degrees). Rejected: heading drifted about 9 deg/min and placed the survivor 4.5 m
  off in run 3.
- **Declination 14.6 degrees alone** (`62022d9`), from the world's `<magnetic_field>`.
  Rejected the same day: it addressed a constant offset, but the real problem was drift,
  and the change "changed nothing" on its own.
- **Frame lag at the end of a turn, or EKF settling after takeoff**, as the cause of the
  remaining rotation. `62022d9` named these as possible causes. The drift measurement in
  `c81d557` replaced them as the main explanation. (Perception already skips frames
  while turning faster than `max_yaw_rate: 0.15` rad/s, `72bca1f`.)
- **Reading Gazebo's true yaw at run time.** Excluded by the ground rule (ADR-0002).
  The record limits ground truth to diagnosis and calibration.
- Not evaluated: changing the world's `<magnetic_field>` to match PX4's lookup, turning
  magnetometer fusion off, or other heading sources. The record does not show these
  being tried.

## Consequences

### Positive

- Heading stays steady over minutes, so detections no longer rotate more the longer the
  vehicle flies.
- Object placement returned to Phase 2 accuracy or better (see Verification).
- The lesson is written down: `REBUILD_PLAN.md` now says to score missions by the final
  position against the SDF, not by the agent's success flag.

### Negative and risks

- **The calibration depends on the world and the PX4 version.** The compose comment
  says: "Re-check if the world or PX4 version changes." The `hajj_sar.sdf` header says
  the calibration depends on the location and must be re-checked if it moves. The Hajj
  world keeps the same location (`PAPER_REPRODUCTION.md`: "Same location as the old
  world, so the heading calibration still holds"). Both world files also carry the same
  `<magnetic_field>` and `<spherical_coordinates>` values.
- **A small offset may remain.** After the fix, the error facing north was -4.5 to
  -3.8 degrees just after takeoff, and facing east -0.9 to -0.6 degrees.
  `REBUILD_PLAN.md`: "Possibly a few degrees of heading-dependent offset remain."
- **This is a simulator fix.** The declination was calibrated against Gazebo's true
  yaw, and the compose comment calls it the "Declination of the simulated
  magnetometer". Inferred: the values are not a recommendation for a real vehicle.
- The parameters are applied a few seconds after PX4 starts (ADR-0010), so the very
  first moments after boot run on the defaults.

### Follow-ups

- Re-check the heading against Gazebo's true yaw after any world-location or PX4 version
  change (compose comment, `hajj_sar.sdf`).
- Look into the possible heading-dependent offset of a few degrees (`REBUILD_PLAN.md`).
  No work on it is recorded yet.
- Run the Phase 3 mission about 10 times and record the success rate by final position
  against (8, 4) (`REBUILD_PLAN.md`, "Next").

## Verification

All checks below compare PX4's heading with Gazebo's true yaw, for diagnosis only.

- With heading-only fusion and 14.6 degrees: error held at -6.2 to -7.4 degrees over a
  minute, steady to about +/-0.6 degrees (`c81d557`, `compose.yaml`).
- After a fresh boot with 8.0 degrees (`a0162ed`): facing north -4.5 to -3.8 degrees in
  the first minute after takeoff; facing east -0.9 to -0.6 degrees, steady over 3
  minutes (no drift).
- Phase 2 re-check at (3, 4, 5) facing east (`a0162ed`): survivor placed at
  (7.83, 3.96), 0.18 m from its SDF position (before the fix: 0.33 m on 2026-11-16).
  Fire placed at (11.13, 4.59), 1.3 m off; depth sees its near surface about 8 m away.
- The paper captures report "heading within 0.33 deg" (`PAPER_RESULTS.md`). That figure
  compares PX4's own estimate with the planned heading (`capture.py`), so it does not
  measure this error.
- No unit test covers this decision; it is a simulator configuration.

## History

- 2026-11-22 (`62022d9`): declination set to 14.6 degrees with `EKF2_DECL_TYPE=0`,
  based on a constant-offset diagnosis.
- 2026-11-22 (`c81d557`): diagnosis corrected to drift; `EKF2_MAG_TYPE=1` added and the
  declination calibrated to 8.0 degrees.
- 2026-11-22 (`a0162ed`): fix verified after a fresh boot; Phase 2 re-check passes.
- 2026-11-30 (`c941abc`): Hajj world added at the same location and magnetic field, so
  the calibration still applies.
