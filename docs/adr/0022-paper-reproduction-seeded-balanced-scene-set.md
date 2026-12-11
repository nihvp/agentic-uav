# ADR-0022: Reproduce the paper on a seeded, balanced 44-scene set whose ground truth only the evaluation harness reads, never the systems under test

- **Status:** Accepted, amended 2026-11-23 (whole-body in-view check with a 20 px margin; spawner waits for queued models; spawner verifies the exact set of people after the scene 32 incident)
- **Date:** 2026-11-23
- **Related:** ADR-0023 (how each scene is captured and analysed), ADR-0025 (scoring joins results with this ground truth), ADR-0026 (the Hajj-style world reuses the same scene set), ADR-0004 (Gazebo/PX4 simulation the scenes are spawned into), ADR-0008 (the patched camera whose geometry the layout uses), ADR-0014 (YOLO detector used by the baseline), ADR-0021 (scene generator is plain Python, testable with pytest)
- **Evidence:** commits `8f40761`, `d13d753`, `8952487`, `9aa0eb1`, `c941abc`; files `src/agentic_uav/agentic_uav/experiment/scenes.py`, `src/agentic_uav/agentic_uav/experiment/spawn.py`, `experiments/paper/scenes.json`, `src/agentic_uav/test/test_experiment.py`, `docs/PAPER_REPRODUCTION.md`, `docs/PAPER_RESULTS.md`

## Context

The end goal of the `paper-sim` branch is to reproduce Section 4 of Koubaa & Gabr,
"Agentic UAVs" (arXiv 2509.13352v2). In that experiment a UAV (unmanned aerial vehicle)
looks at a crowd. In *normal* scenes everyone stands upright and the correct response is
no intervention. In *emergency* scenes one person lies motionless, isolated from the
crowd. The paper compares a rule-based system (YOLO object detector only) with
"agentic" systems that use an LLM (large language model), on n = 44 balanced samples per
system with identical inputs (`docs/PAPER_REPRODUCTION.md`, "The paper's experiment").

The paper's own scenes are not part of this repository. So the project needed its own
scene set that:

- has the same size and balance (44 samples, half normal, half emergency);
- can be rebuilt identically on any machine (the stack runs on a remote VM, virtual machine, ADR-0006);
- gives a ground truth (label, number and pose of people) for scoring correctness,
  which the paper does not report;
- keeps that ground truth away from every system under test, so no system can "see" the
  answer.

Three failures on the VM shaped the final form (all on 2026-11-23):

1. The first layout checked only body centres. The first capture of scene 1 showed the
   lying person at the frame corner with the head cut off (commit `8952487`).
2. Gazebo's create service replies before the model exists. On the VM only 1 of 13
   people existed when the spawner checked right after the replies (commit `d13d753`).
3. In run 1, scene 32 was captured with scene 31's 9 people still present. The
   spawner's `gz model --list` call timed out, and the empty reply was read as an empty
   world (commit `9aa0eb1`, `docs/PAPER_REPRODUCTION.md` "First results").

## Decision

**Scene generator** (`experiment/scenes.py`, standard library only, because it also runs
in the `sim` container, which has no numpy):

- `generate()` draws 44 scenes from `random.Random(seed)` with `seed = 0`. Labels are
  22 `normal` and 22 `emergency`, shuffled. `n` must be even.
- Each scene is laid out around a look-at point L near the site `(30.0, -20.0)` (ENU, east-north-up, map
  frame, metres; jitter of +/-2 m). The comment says the site is clear of the
  `search_and_rescue` world's objects, which are all within 15 m of home.
- The viewpoint is at `altitude = 6.0` m, `altitude` metres behind L, with a random
  heading (0 to 360 deg). With the camera pitched 45 deg down, L is on the camera's
  centre ray.
- Crowd: 6 to 12 standing people in a disc of radius 2.0 m centred 1.5 m beyond L, at
  least 0.8 m apart.
- Emergency: one extra lying person, nearer than L (`u` in -2.5 to -0.5 m), off to one
  side (`|v|` in 1.5 to 3.5 m), and at least 2.0 m from every standing person.
- **Whole-body in-view check:** every candidate person is projected into the image with
  a pinhole model of the sim camera (640x360, horizontal field of view 69 deg, pitch
  0.785 rad, mount 0.132 m forward and 0.261 m up). Standing bodies are checked at feet
  and head (1.75 m); lying bodies at both ends (half length 0.85 m) and at 0 and 0.3 m
  height. Every point must be at least `margin_px = 20` px inside the frame, otherwise
  the position is drawn again.
- The result, with the full config, is written to `experiments/paper/scenes.json`
  (committed). The committed file holds 44 scenes, 22 emergency, 436 people.

**Ground-truth boundary.** `scenes.json` is the ground truth. The label and the people
are read only by the spawner (to place people), the scorer (to judge results) and,
after scoring, the figure script `scripts/paper_figures.sh` (to print the ground truth
next to each example in `docs/figures/paper/examples.md`). The capture step loads the
file but uses only the viewpoint and heading (ADR-0023). The analysers do not read it. No agent layer reads it.

**Spawner** (`experiment/spawn.py`, runs in the `sim` container with the `gz` command-line tool):

- Removes every model whose name starts with `exp`, then verifies none are left (up to
  3 attempts).
- Spawns each person as a static "Standing person" from Fuel (Gazebo's online model library) through
  `/world/<world>/create` (since `c941abc`, `model://ihram_person` when the world is
  `hajj_sar`; ADR-0026). A lying person is the same model rolled 90 deg, centred on its
  `(x, y)` with `BODY_LENGTH = 1.7` m and lifted `LYING_Z = 0.15` m.
- Waits up to `--wait` = 180 s until every person of the scene exists.
- Treats an empty `gz model --list` reply as a failed query, not an empty world, and
  retries it (3 attempts).
- Exits with an error unless the world holds **exactly** the scene's people: none
  missing and none from another scene.

## Alternatives considered

- **Check only body centres** (first layout, `8f40761`). Replaced in `8952487` because
  the first capture cut a lying person's head off at the frame edge.
- **Check for the models once, right after the create replies** (first spawner,
  `8f40761`). Replaced in `d13d753` by polling for the models, because the reply comes
  before the model is built.
- **Read an empty model list as an empty world** (spawner before `9aa0eb1`). Replaced
  after the scene 32 incident.
- Not evaluated: using the paper's own scene images, or hand-placed scenes. The record
  does not show either being considered.

## Consequences

### Positive

- The same 44 scenes can be regenerated anywhere from seed 0, and the committed
  `scenes.json` fixes them for all runs.
- Balance matches the paper (22/22), so the paper's metrics apply directly.
- Correctness can be scored against a ground truth that no system saw.
- Every person is fully in the frame, so a miss is the system's fault, not the layout's.
- A leftover person from an earlier scene can no longer leak into a sample.

### Negative and risks

- The scenes are easy: one clearly isolated person lying on bare ground. The
  `qwen3-vl:8b` agentic system scored 44/44 on situation, which
  `docs/PAPER_REPRODUCTION.md` calls a ceiling effect (`docs/PAPER_RESULTS.md`,
  "Limitations": "Easy scenes").
- Generic Gazebo person models, not a Hajj crowd in white clothing (addressed by
  ADR-0026).
- The ground-truth boundary is kept by code structure (the analyser does not import the
  scene module), not by file permissions.
- The camera constants are duplicated in `SceneConfig`, `params.yaml`, `compose.yaml` and
  `capture.py` defaults; they must be kept equal by hand.

### Follow-ups

- Harder scenes: a lying person close to or partly hidden by the crowd, sitting people,
  other altitudes (`docs/PAPER_RESULTS.md`, "Next steps" item 1; plan B in
  `docs/PAPER_REPRODUCTION.md`).

## Verification

- `src/agentic_uav/test/test_experiment.py`:
  `test_balanced_and_deterministic` (22/22, same seed gives same scenes),
  `test_layout_rules` (crowd size, spacing, isolation, one lying person in emergencies),
  `test_whole_bodies_are_in_the_camera_view` (checked with the perception layer's own
  camera model, 15 px bound), `test_generator_projection_matches_camera_model`,
  `test_lying_extent_matches_spawn`, `test_json_round_trip`,
  `test_lying_sdf_is_centred_on_the_person`, `test_wait_for_models_that_appear_later`,
  `test_model_list_failure_is_not_an_empty_world`.
- On the VM, scene 1 spawned with 13/13 people and the lying person flat on the ground;
  all people were in the captured frame (`docs/PAPER_REPRODUCTION.md`, "Status").
- Scene 32 was recaptured after the fix and re-analysed with `--only 32`; the reported
  run-1 table includes the corrected sample.

## History

- 2026-11-23 (`8f40761`): seeded, balanced generator; `scenes.json` (seed 0, 44 scenes,
  403 people); spawner through Gazebo create/remove services.
- 2026-11-23 (`d13d753`): spawner waits for queued models (up to 180 s).
- 2026-11-23 (`8952487`): whole-body in-view check with a 20 px margin; `scenes.json`
  regenerated (same seed and labels, new positions).
- 2026-11-23 (`9aa0eb1`): spawner verifies the exact set of people (scene 32 incident).
- 2026-11-30 (`c941abc`): spawner picks the person model by world (ADR-0026).
