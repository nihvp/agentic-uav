# ADR-0007: The Gazebo server renders headless through EGL on the NVIDIA GPU, PX4 attaches in standalone mode, the GUI renders with Mesa; mount the NVIDIA glvnd EGL vendor file

- **Status:** Accepted, amended 2026-11-16 (`b38d1bd`: NVIDIA EGL vendor file mounted, same day)
- **Date:** 2026-11-16
- **Related:** ADR-0004 (Gazebo Harmonic and PX4 SITL), ADR-0005 (`compose.gpu.yaml` and `scripts/run.sh`), ADR-0006 (the remote VM whose desktop is not on the NVIDIA GPU), ADR-0008 (the camera this server renders), ADR-0010 (PX4 parameters applied by the same entrypoint)
- **Evidence:** `d7eae12`, `b38d1bd`, `dde7834`, `23c9336`, `dbedd45`, `c941abc`; `docker/sim_entrypoint.sh`, `compose.gpu.yaml`, `docker/10_nvidia_egl.json`, `compose.yaml` (`GZ_GUI_GPU`), `docs/REBUILD_PLAN.md` (status 2026-11-16), `docs/RUN_GUIDE.md` (troubleshooting)

## Context

Terms used here: the Gazebo **server** runs physics and renders the sensors (here, the
drone's camera). The Gazebo **GUI** is only the window a person watches. GLX is the way
OpenGL draws through an X11 display (X11 is the Linux window system; `$DISPLAY` names
the X11 screen to draw on). EGL is a way to use OpenGL without any display.
glvnd is the library that picks which OpenGL/EGL driver ("vendor") to load; it finds EGL
vendors through JSON files in `/usr/share/glvnd/egl_vendor.d/`. Mesa is the open-source
OpenGL implementation; llvmpipe is its CPU software renderer. PX4 SITL is the PX4
autopilot running against the simulator; in lockstep mode the simulation clock only
advances together with PX4.

Until 2026-11-16 the sim entrypoint ran `make px4_sitl gz_x500_depth`, and PX4's own
scripts started Gazebo.

On the remote VM (ADR-0006) this failed. The X desktop shown through AnyDesk is not driven
by the NVIDIA GPU. PX4's launch rendered over GLX on `$DISPLAY` and failed with
`X Error ... NV-GLX BadValue`. The result: no camera images, "a stalled lockstep clock"
(entrypoint comment), and no PX4 data (`docs/REBUILD_PLAN.md`).

After the first fix, a second problem appeared. The NVIDIA Container Toolkit mounted
`libEGL_nvidia` into the container but no glvnd vendor file for it. glvnd therefore only
offered Mesa, and the server rendered the camera on llvmpipe at ~4.5 Hz of the configured
10 Hz (`b38d1bd`).

## Decision

`docker/sim_entrypoint.sh` starts Gazebo itself, in three steps, before PX4 (`d7eae12`):

1. **Server, headless on the GPU.** It sources PX4's `build/px4_sitl_default/rootfs/gz_env.sh`
   for model, world and plugin paths, then runs
   `gz sim --verbose=${GZ_VERBOSE:-1} -r -s --headless-rendering <world>.sdf`. It checks
   up to 120 times, one second apart, whether the service `/world/<world>/scene/info` has
   providers, and exits if the server process dies. If the checks run out, the script
   carries on without an error.
2. **GUI, optional, on Mesa.** Unless `HEADLESS` is set, it starts `gz sim -g` with
   `__GLX_VENDOR_LIBRARY_NAME=mesa` and `LIBGL_ALWAYS_SOFTWARE=1`. The comment: "The GUI only
   draws the view, so Mesa software rendering is fine and works on any X server."
   `GZ_GUI_GPU=1` (in `compose.yaml`, default `0`) tries the NVIDIA GLX driver instead.
   GUI output is prefixed `[gz gui]`.
3. **PX4 attaches.** `PX4_GZ_STANDALONE=1` and `PX4_GZ_WORLD=<world>` are exported, then
   `make px4_sitl gz_x500_depth` runs. PX4 "connects to the running world and spawns the
   vehicle into it".

`compose.gpu.yaml` supports this for `sim`:

- `NVIDIA_DRIVER_CAPABILITIES: all` (set since `3269e40`; the comment, reworded in
  `d7eae12`, says "graphics" makes the toolkit mount the NVIDIA EGL libraries).
- Mount (added in `b38d1bd`) `./docker/10_nvidia_egl.json` read-only at
  `/usr/share/glvnd/egl_vendor.d/10_nvidia.json`. The file names
  `"library_path" : "libEGL_nvidia.so.0"`. The compose comment says "Register NVIDIA
  first". Likely reason (inferred): glvnd reads vendor files in name order, so the `10_`
  prefix puts NVIDIA ahead of Mesa; the repository does not explain the prefix.
- The earlier `__GLX_VENDOR_LIBRARY_NAME: nvidia` setting in the overlay was removed
  (`d7eae12`).

Without the NVIDIA runtime, `scripts/run.sh` skips the overlay and sets
`LIBGL_ALWAYS_SOFTWARE=1`, so the stack still starts on CPU rendering.

## Alternatives considered

- **Let PX4 start Gazebo (GLX on `$DISPLAY`).** The original setup (`e345770`). Rejected on
  the remote VM: `NV-GLX BadValue`, no camera, stalled clock (`d7eae12`).
- **Force the NVIDIA GLX vendor (`__GLX_VENDOR_LIBRARY_NAME: nvidia`).** Set in
  `compose.gpu.yaml` on 2026-11-15 (`3269e40`), removed in `d7eae12`. The record does not
  say it was tested on its own; it was part of the setup that produced the GLX error.
- **GUI on the NVIDIA GPU.** Kept as an opt-in (`GZ_GUI_GPU=1`), not the default. The
  record does not state that it was tried on the VM.
- **Server rendering on llvmpipe (no vendor file).** What happened before `b38d1bd`:
  camera ~4.5 Hz of 10 Hz. Rejected.
- Not evaluated: the record shows no attempt to move the VM's X desktop onto the NVIDIA
  GPU, or to use a virtual display server.

## Consequences

### Positive

- Camera rendering no longer depends on the desktop or on `$DISPLAY`. The same server
  start works with or without a GUI, and over SSH with `--headless`.
- The camera renders on the GPU at close to its configured rate (9.9 Hz of 10 Hz, see
  Verification).
- Closing the GUI window leaves the simulation running; a viewer can be attached later
  with `docker compose exec sim gz sim -g` (`docs/RUN_GUIDE.md` section 8).

### Negative and risks

- The entrypoint now copies part of PX4's launch logic (`gz_env.sh`, world path, standalone
  mode). A PX4 upgrade can break it; it exits with "missing ... gz_env.sh; rebuild the sim
  image" if the file is absent.
- The GUI on Mesa uses CPU. The Fedora-era run guide already called the window "heavier".
- The vendor file works around what the NVIDIA Container Toolkit mounted on this host.
  It is a fixed copy in the repository, so it has to be re-checked if the host driver or
  toolkit changes. No such re-check is recorded.
- If the overlay is missing, Gazebo renders on llvmpipe; `scripts/run.sh` prints only a
  one-line notice. The run guide lists the symptom
  ("slow, `llvmpipe` in logs") and the cause.

### Follow-ups

- `docs/REBUILD_PLAN.md` still says "(GPU rendering not yet confirmed)" in the 2026-11-16
  status, although commit `23c9336` reports the confirmation. The plan text should be
  updated.
- `GZ_GUI_GPU=1` has no recorded test result.

## Verification

- Commit `23c9336` (2026-11-16), message: "GPU rendering confirmed on the VM, camera 9.9 Hz,
  CPU profile". The camera rate before the vendor file was ~4.5 Hz (`b38d1bd`). The CPU
  profile itself is not in the repository.
- After this change, the Phase 1 and Phase 2 re-checks passed on the VM (`dbedd45`), which
  needs PX4 data and camera images from this server.
- The paper reproduction captured all its frames from this server (ADR-0023).
- Since `c941abc` (2026-11-30) the same entrypoint adds `/worlds/models` to
  `GZ_SIM_RESOURCE_PATH` for the server and the GUI, for the `hajj_sar` world models.
- No unit test covers this; it is checked by running the stack.

## History

- 2026-11-03 (`e345770`): PX4's `make px4_sitl` starts Gazebo; `compose.gpu.yaml` maps
  `/dev/dri` (Fedora VM).
- 2026-11-15 (`3269e40`): NVIDIA overlay with `__GLX_VENDOR_LIBRARY_NAME: nvidia`.
- 2026-11-16 (`d7eae12`): server started by the entrypoint with `--headless-rendering`, PX4 in
  standalone mode, GUI on Mesa.
- 2026-11-16 (`b38d1bd`): NVIDIA EGL vendor file mounted.
- 2026-11-16 (`23c9336`): GPU rendering confirmed, camera 9.9 Hz (commit message).
