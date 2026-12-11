# ADR-0010: Apply PX4 SITL parameters from `PX4_PARAM_*` environment variables after PX4 has started

- **Status:** Accepted, amended 2026-11-15 (offboard-loss timeout 3 s and hold action added for the Fedora VM; TODO to return them to PX4 defaults added when moving to the GPU VM)
- **Date:** 2026-11-03
- **Related:** ADR-0004 (PX4 SITL in the sim image), ADR-0005 (values set in `compose.yaml`), ADR-0006 (the move to the GPU VM that should make the stall workaround unnecessary), ADR-0009 (the action layer whose setpoints the offboard-loss failsafe watches), ADR-0011 (the heading parameters use the same mechanism)
- **Evidence:** `45370ed` (introduced: mechanism, `NAV_DLL_ACT`, `COM_RCL_EXCEPT`), `72bca1f` (`COM_OF_LOSS_T`, `COM_OBL_RC_ACT`), `3269e40` (TODO), `c81d557` (EKF2 parameters via the same path); `docker/sim_entrypoint.sh` (`apply_params`), `compose.yaml` (`PX4_PARAM_*`), `docs/REBUILD_PLAN.md` ("Move to the remote GPU VM"), `docs/RUN_GUIDE.md` (troubleshooting, rules)

## Context

Terms: PX4 is the autopilot. SITL (software-in-the-loop) runs PX4 against a simulated
vehicle. PX4 is configured through named *parameters*. A *ground station* (for example
QGroundControl) is the operator's desktop program linked to the vehicle. RC means the
pilot's radio control. *Offboard mode* is the PX4 mode in which an outside program
streams setpoints (targets); a *failsafe* is PX4's automatic reaction when something is
lost. EKF2 is PX4's state estimator (extended Kalman filter, version 2). VM means
virtual machine; GPU means graphics processing unit.

This stack has no ground station and no RC. The action layer streams setpoints from the
`agent` container (ADR-0009). Some PX4 defaults did not fit that setup:

- PX4 needed parameter changes to arm with no ground station (commit `45370ed`: "set
  NAV_DLL_ACT=0 so it arms with no ground station").
- On the Fedora VM (aarch64, about 4.8 GB RAM) the VM "stalled for over a second"
  (`compose.yaml`). Setpoints then stopped for longer than PX4 allowed, and "VM stalls
  tripped the PX4 offboard failsafe" (`REBUILD_PLAN.md`).

Setting parameters early did not work. The script comment and commit `45370ed` say
values set during startup do not stick, because the SITL startup scripts set their own
defaults afterwards.

## Decision

**Mechanism.** Any environment variable of the `sim` service named
`PX4_PARAM_<NAME>=<value>` becomes a PX4 parameter. `apply_params` in
`docker/sim_entrypoint.sh` runs in the background:

1. Poll once per second, up to 600 times, until `px4-param show SYS_AUTOSTART` works
   (PX4 is up).
2. Wait 5 more seconds.
3. For each `PX4_PARAM_*` variable, in sorted order, log
   `[sim_entrypoint] param set <NAME> <value>` and run `px4-param set <NAME> <value>`.
   A failed set is ignored (`|| true`).

**Values** (`compose.yaml`, with the reasons given in its comments):

| Parameter | Value | Reason recorded |
|---|---|---|
| `NAV_DLL_ACT` | `0` | "No ground station: allow arming without one" |
| `COM_RCL_EXCEPT` | `4` | "skip RC-loss failsafe in offboard" |
| `COM_OF_LOSS_T` | `3` | "give offboard setpoints 3 s before the failsafe" (Fedora VM stalls) |
| `COM_OBL_RC_ACT` | `5` | "hold position (5) instead of landing when it does trigger" |

The last two carry a TODO in `compose.yaml`: "TODO(remote VM): measure, then return to
PX4 defaults if no stalls."

The heading parameters `EKF2_MAG_TYPE`, `EKF2_DECL_TYPE` and `EKF2_MAG_DECL` use the
same mechanism. ADR-0011 records them.

## Alternatives considered

- **Set the parameters during PX4 startup.** Rejected: "Setting them
  during startup does not stick: the SITL scripts set their own defaults afterwards"
  (`sim_entrypoint.sh`, `45370ed`).
- **Keep PX4's default offboard-loss timeout.** Not workable on the Fedora VM, where
  stalls over a second tripped the failsafe. The plan is to go back to it once
  measurements on the GPU VM show no stalls (TODO). The record does not state PX4's
  default values.
- **Land on offboard loss.** The compose comment chooses "hold position (5) instead of
  landing". The record does not say more about the reason.
- Not evaluated: a PX4 parameter file or custom startup script baked into the image,
  or setting parameters from a ground station. The record does not show these being
  considered.

## Consequences

### Positive

- PX4 settings are in version control, next to the other sim settings. A change
  takes effect when the stack is started again (`RUN_GUIDE.md`: after a `compose*.yaml`
  change, stop the stack and start it with `--build`). The entrypoint itself is mounted
  from the repo, so edits to `apply_params` need no image rebuild (`compose.yaml`).
- One generic path serves every parameter. The heading fix (ADR-0011) only needed new
  `compose.yaml` lines.
- Each applied value is logged in the `sim` output.
- With the 3 s timeout, a stall shorter than 3 s should no longer trip the failsafe.
  By the compose comment, a longer loss should make the vehicle hold its position
  instead of landing. The record does not show the hold action being tested: the
  `action_node.py` comment added in the same commit (`72bca1f`) still gives "AUTO_LAND
  after an offboard-loss failsafe" as its example, and the `RUN_GUIDE.md`
  troubleshooting row for `controller_state: EXTERNAL` is titled "Drone lands by
  itself".

### Negative and risks

- **Parameters arrive late.** For about 5 seconds after PX4 is ready, plus the polling
  time, PX4 runs on its defaults. Flying in that window uses the wrong settings. The
  record does not say whether every parameter takes effect without a PX4 reboot. For
  the EKF2 parameters, the heading verification after a fresh boot (`a0162ed`,
  ADR-0011) is consistent with them taking effect through this sequence.
- **Failures are quiet.** A failed `px4-param set` is ignored. A typo in a parameter
  name only shows in the log.
- **Safety margins are looser.** A 3 s timeout lets PX4 keep flying on the last
  setpoint for up to 3 s after setpoints stop. RC loss in offboard is not a failsafe
  trigger ("skip RC-loss failsafe in offboard"). Inferred: these settings suit a
  simulator with no pilot and should not be copied to a real vehicle as they are.
- `RUN_GUIDE.md` rule: "Never restart `agent` mid-flight", because it "stops offboard
  setpoints and triggers the PX4 failsafe". If PX4 leaves offboard while the action
  layer is running, the layer reports `controller_state: EXTERNAL`; the troubleshooting
  table says to send TAKEOFF to resume, or RTL (return to launch).

### Follow-ups

- TODO in `compose.yaml`: measure stalls on the GPU VM, then return `COM_OF_LOSS_T` and
  `COM_OBL_RC_ACT` to PX4 defaults if there are none. `REBUILD_PLAN.md` (order of work,
  step 3) also lists "offboard loss timeout" among the VM-stall workarounds to
  re-measure. No such measurement is recorded yet.
- `REBUILD_PLAN.md` Phase 1 mentions "PX4's own geofence params". None are set through
  this mechanism yet.

## Verification

- `45370ed`: with `NAV_DLL_ACT=0` and `COM_RCL_EXCEPT=4`, PX4 armed and flew takeoff,
  hold, `NavigateTo` and RTL in SITL with no ground station.
- GPU VM Phase 1 re-check (`REBUILD_PLAN.md`): takeoff, `NavigateTo` and RTL with "no
  failsafes". This was with the 3 s timeout still set, so it does not show whether the
  defaults would also work.
- The heading verification in ADR-0011 (`a0162ed`) shows the EKF2 parameters set
  through this path took effect after a fresh boot.
- Not yet verified: whether the GPU VM still stalls (the TODO measurement). There is no
  unit test for `apply_params`.

## History

- 2026-11-03 (`45370ed`): `apply_params` added; `NAV_DLL_ACT=0`, `COM_RCL_EXCEPT=4`.
- 2026-11-15 (`72bca1f`): `COM_OF_LOSS_T=3`, `COM_OBL_RC_ACT=5`, because the Fedora VM
  stalled for over a second.
- 2026-11-15 (`3269e40`): comment narrowed to "The Fedora VM"; TODO added to return to
  defaults after measuring on the GPU VM.
- 2026-11-22 (`62022d9`, `c81d557`): EKF2 heading parameters added through the same
  mechanism (ADR-0011).
