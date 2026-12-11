# ADR-0023: Capture frames by flying through the action layer to a steady hover, then analyse every system offline on the same saved frame

- **Status:** Accepted, amended 2026-11-23 (`--only` to redo chosen scenes) and 2026-11-24 (`--no-think` runs stop if the model still thinks)
- **Date:** 2026-11-23
- **Related:** ADR-0022 (scene set and viewpoints), ADR-0024 (models used by the agentic analyser), ADR-0025 (scorer reads the JSONL results), ADR-0009 (action layer is the only owner of PX4 offboard control), ADR-0012 (NED/ENU frames in the saved pose), ADR-0021 (ROS-free capture helpers tested with pytest), ADR-0026 (Hajj-world captures go to a separate directory)
- **Evidence:** commits `56b1a0b`, `6e941a8`, `9aa0eb1`, `1f2cfc3`, `5af8747`, `9dba7c5`; files `src/agentic_uav/agentic_uav/experiment/capture.py`, `src/agentic_uav/agentic_uav/experiment/capture_io.py`, `src/agentic_uav/agentic_uav/experiment/analyse.py`, `scripts/capture_scenes.sh`, `scripts/demo_scene.sh`, `src/agentic_uav/test/test_experiment.py`, `src/agentic_uav/test/test_analyse.py`, `docs/PAPER_REPRODUCTION.md`, `docs/PAPER_RESULTS.md`

## Context

The paper compares systems on "identical inputs" (`docs/PAPER_REPRODUCTION.md`). Here
the systems differ in speed by three orders of magnitude: YOLO (an object detector)
takes about 0.018 s per frame; the thinking vision LLM (large language model) took 21.6 s on average (`docs/PAPER_RESULTS.md`).
The pipeline plan states the reason for working offline: each system analyses the same
saved frame "so every system sees identical input" (`docs/PAPER_REPRODUCTION.md`,
"Pipeline", step 4).

Other forces:

- PX4 is the flight controller software. In this stack the action layer is "the single
  owner of PX4 offboard control" (docstring of `action/action_node.py`; ADR-0009).
  Offboard control means an outside program sends PX4 its position setpoints.
- The first request to a freshly loaded model is slow. On the VM (the remote virtual machine) the first image
  answer took 27 s while the model loaded; warm answers took 0.6-1.3 s
  (`docs/PAPER_REPRODUCTION.md`, "Status").
- A 44-scene run takes long and can fail midway (VM load, Gazebo timeouts). Runs must be
  resumable.
- Gazebo knows the drone's true pose. That is useful for checking PX4's estimate, but
  must never reach a system under test.

## Decision

**Capture** (`experiment/capture.py`, agent container; batch: `scripts/capture_scenes.sh`):

- Uses only the action layer's normal interfaces: the `/action/flight_command` service
  (`TAKEOFF`, `RTL` = return to launch) and the `/action/navigate_to` action, with
  `acceptance_radius = 0.3` m and `--nav-timeout` 120 s. It takes off to the scene's
  altitude if the drone is on the ground, and stays airborne between scenes.
- Reads from `scenes.json` only the viewpoint and heading, never the label or people.
- Waits for a steady hover (`capture_io.is_settled`): over a 2 s window, every sample of
  PX4's local position has speed at most 0.15 m/s and the heading turns at most
  0.03 rad/s. The samples must cover at least 80 % of the window. Timeout 30 s.
- Saves 3 frames at least 0.5 s apart to `experiments/paper/captures/scene_NN/`:
  `rgb_K.png`, `depth_K.npz` (float32 metres, key `depth`) and `meta.json` with the
  planned viewpoint, PX4 pose per frame, camera pose and intrinsics, offset and heading
  error from the plan, and settle time. `meta.json` is written atomically (temp file,
  then rename). It holds no label and no people.
- After each capture, the batch script stores Gazebo's true drone pose
  (`gz model -m x500_depth_0 -p`) in `eval_true_pose.txt`, **for scoring only**.
  Analysers must not read it.
- The batch script skips scenes that already have `meta.json`, lists failed scenes, and
  sends `RTL` at the end.

**Analyse** (`experiment/analyse.py`, agent container), offline:

- Every system reads the same frame per scene: the first frame in `meta.json`,
  `rgb_0.png`. The module reads neither `scenes.json` nor `eval_true_pose.txt`.
- `--system rule`: YOLOv11 (`yolo11s.pt`, confidence 0.25) person detections only.
- `--system agentic`: the same YOLO detections plus the PNG to a vision LLM (ADR-0024).
- Before the first sample, each system runs once **untimed** on a blank 640x360 frame,
  so model loading is not counted.
- Per sample it records YOLO time, LLM time, total `processing_time_s` (YOLO plus LLM),
  raw reply, thinking text, token counts and the normalised output.
- Results go to JSONL files (one JSON object per line): `results/rule.jsonl` or
  `results/agentic_<model>[_nothink].jsonl` (characters other than letters, digits and
  `.` in the model name become `-`), one line per scene, flushed after each line. Scenes already in the file are skipped,
  so a run resumes. `--only N ...` redoes chosen scenes; the scorer keeps the last record
  per scene.
- `--no-think` sends `reasoning_effort: "none"`. If the warm-up reply still contains
  thinking text, the run stops with exit code 2 (added 2026-11-24).

**Demo isolation.** `scripts/demo_scene.sh` writes only to `experiments/paper/demo/`, so
a live demo cannot change the recorded captures or results.

## Alternatives considered

- **Each system flies and analyses live frames.** The record does not describe this as
  tried. The plan from the first commit (`8f40761`) already said "offline on the saved
  frames so every system sees identical input".
- **Flying to viewpoints outside the action layer.** Not used; `capture.py` states it
  "uses the action layer's normal interfaces". Likely reason (inferred): ADR-0009 makes
  the action layer the only publisher of PX4 setpoints.
- **Turning thinking off on `qwen3-vl:8b` with `--no-think`** (`1f2cfc3`). It did not
  work (measurements in ADR-0024). The guard in `5af8747` stops such runs; a separate
  instruct model is used instead (ADR-0024).
- Not evaluated: analysing all 3 saved frames, or a live patrol. The record does not
  state why only `rgb_0.png` is analysed. "Evidence over several frames" and "live
  patrol with tracked IDs" (identities) are listed as future work (plan after the 2026-11-30
  supervisor meeting).

## Consequences

### Positive

- All systems are compared on the identical image, as the paper requires.
- New models can be added later on the same frames without flying again. On 2026-11-30,
  `gemma3:4b` and `qwen3-vl:8b-instruct` were run on the existing 44 captures with
  `scripts/rerun_models.sh` (ADR-0024).
- Timing excludes model loading.
- Interrupted captures and analyses resume; a bad scene can be recaptured and
  re-analysed alone (scene 32, `--only 32`).
- `meta.json` records PX4's offset and heading error from the plan, and
  `eval_true_pose.txt` keeps Gazebo's true pose, so hover accuracy can be checked
  without any system seeing it. `score.py` reads neither file; the record does not say
  how the reported hover numbers were computed.

### Negative and risks

- Offline analysis measures perception and reasoning on a still image, not the live
  loop. Respond actions (land-and-deploy, alert) are not executed per sample.
- Only frame 0 is analysed; frames 1 and 2 and the depth images are unused so far.
- The "do not read the ground truth" rule is a convention in code and comments, not
  enforced by file access.
- The camera mount values in `capture.py` defaults must match `params.yaml` and
  `CAMERA_PITCH_RAD` in `compose.yaml` by hand.

### Follow-ups

- Respond step: MCP (Model Context Protocol) alert tool and land-and-deploy, shown in a separate demo run
  ("landing in every sample would dominate time"); still unchecked in
  `docs/PAPER_REPRODUCTION.md` "Status".
- Plan B after the 2026-11-30 meeting: LLM called only on events, evidence over several
  frames, verify before acting.

## Verification

- Hover accuracy over the 44 captures: 0.002-0.31 m from the planned spot, heading
  within 0.33 deg (`docs/PAPER_RESULTS.md`). Scene 1: 0.2 m from the plan, steady after
  7 s (`docs/PAPER_REPRODUCTION.md`).
- Repeatability: a second run of the same model on the same frames gave the same verdict
  on 43 of 44 scenes; the 44th was an unparseable reply after 159 s.
- Unit tests: `test_settled_needs_a_full_steady_window` and
  `test_capture_meta_round_trip` in `src/agentic_uav/test/test_experiment.py`;
  `test_capture_frames_and_resume` (frame selection, resume, result names) in
  `src/agentic_uav/test/test_analyse.py`.

## History

- 2026-11-23 (`56b1a0b`): capture step and batch script; `eval_true_pose.txt`.
- 2026-11-23 (`6e941a8`): offline analysers, untimed warm-up, resumable JSONL.
- 2026-11-23 (`9aa0eb1`): `--only` to redo chosen scenes.
- 2026-11-23 (`1f2cfc3`): `--no-think` option.
- 2026-11-24 (`5af8747`): stop `--no-think` runs whose model still thinks.
- 2026-11-24 (`9dba7c5`): demo script writes to `experiments/paper/demo/` only.
- 2026-11-30 (`c941abc`): `CAPTURES=captures_hajj` writes to a separate directory
  (ADR-0026).
