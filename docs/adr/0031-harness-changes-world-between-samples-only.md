# ADR-0031: The evaluation harness may change the simulated world between samples (spawn and remove models through Gazebo services), but never during a sample, and no agent layer may change it at all

- **Status:** Accepted, amended 2026-11-23 (the spawner waits for queued models, `d13d753`; it verifies the exact set of people, `9aa0eb1`) and 2026-11-30 (world name from `PX4_GZ_WORLD`, person model chosen by world, `c941abc`). In force for the paper reproduction. How the rule applies to the Phase 6 scenario runner and to the planned live patrol is not decided.
- **Date:** 2026-11-23
- **Related:** ADR-0002 (ground rule: no layer reads ground truth or fakes an outcome; v0's survivor teleport), ADR-0022 (how the spawner and the scene file work), ADR-0023 (what a "sample" is: capture at a steady hover, then offline analysis), ADR-0007 (`docker/sim_entrypoint.sh` starts the Gazebo server once and PX4 attaches to it), ADR-0009 (the action layer is the only component that moves the drone), ADR-0026 (the spawner picks the person model by world), ADR-0013 and ADR-0018 (perception and mission memory, which a mid-mission world change would affect)
- **Evidence:** commits `e345770` (Phase 6 plan), `8f40761`, `d13d753`, `9aa0eb1`, `56b1a0b` (`capture_scenes.sh`), `9dba7c5` (`demo_scene.sh`), `c941abc`, `c67057b` (v0 counter-example, branch `archive/v0`); files `src/agentic_uav/agentic_uav/experiment/spawn.py`, `scripts/capture_scenes.sh`, `scripts/demo_scene.sh`, `compose.yaml` (`sim` service), `docs/REBUILD_PLAN.md` (Phase 6, "What was salvaged from v0"), `docs/PAPER_REPRODUCTION.md` (Pipeline step 2, "First results"), `docs/PAPER_RESULTS.md` (Pipeline), `src/agentic_uav/test/test_experiment.py`, `src/agentic_uav/test/test_hajj_assets.py`

## Context

Gazebo is the physics simulator. It offers services that change a running world:
`/world/<world>/create` adds a model, `/world/<world>/remove` deletes one, and
`/world/<world>/set_pose` moves one. Any program that can reach Gazebo can call them.

**The v0 counter-example.** In the archived prototype (`c67057b`, branch `archive/v0`),
`src/ros_to_gz_relay.py` checked whether a waypoint came near a survivor. If so, it
"evacuated" the survivor: it moved the model to the landing pad with `set_pose` and
logged `RESCUE SUCCESS`. `src/reset_survivor.sh` moved the survivors back with the
same service. So the world changed during a mission, in reaction to what the drone
did, and the change itself was the claimed outcome. The rebuild deleted the relay as a
"competing controller + survivor teleporting" (`docs/REBUILD_PLAN.md`, "What was
salvaged from v0") and set the ground rule that no layer may read simulator ground
truth or fake an outcome (ADR-0002).

**The Phase 6 plan.** The rebuild plan, written on 2026-11-03 (`e345770`), describes
the evaluation phase like this: a scenario runner should "spawn survivors / hazards at
random positions (via world generation, not mid-mission teleporting)", run N missions
and record success rate, time, tool calls and LLM (large language model) tokens. That
means: vary the scenario by generating the world before a mission starts, and never
move objects while a mission runs. Phase 6 has not started: no scenario runner exists
in the code.

**The paper reproduction needs many scenes in one session.** The reproduction of
Koubaa & Gabr uses 44 scenes, each with its own crowd of 6 to 12 people, and one
lying person in emergency scenes (ADR-0022). The capture batch
`scripts/capture_scenes.sh` flies to every scene in turn, and "the drone takes off at
the first scene and stays airborne between scenes". The world therefore has to change
44 times while the simulator and PX4 (the flight controller software) keep running.

Neither earlier statement covers this case. The ground rule is about what the layers
read and report. The Phase 6 plan names world generation as the method. No written
rule said whether a harness may change a running world, and when.

## Decision

1. **Only the evaluation harness changes the world, and only between samples.**
   `experiment/spawn.py` is the harness step that changes the world. Its docstring
   (unchanged since `8f40761`) says: "Scene setup between samples, done by the
   experiment harness ... Nothing moves while a sample is captured."
   `docs/PAPER_REPRODUCTION.md` (Pipeline step 2) says: "Scene setup only; nothing
   moves during a sample, and no agent layer reads the scene file."
2. **How the world is changed.** The spawner runs in the `sim` container with the `gz`
   command-line tool and the Python standard library (`compose.yaml` mounts
   `src/agentic_uav` at `/opt/agentic_uav` and sets `PYTHONPATH` for it). It:
   - removes every model whose name starts with `exp` through `/world/<world>/remove`,
     then checks that none are left (up to 3 attempts);
   - adds the scene's people through `/world/<world>/create` as `<static>true</static>`
     models, so physics cannot move them after they appear;
   - waits up to `--wait` = 180 s for every model to exist, because Gazebo replies to
     `create` before the model is built (`d13d753`);
   - exits with an error unless the world holds exactly that scene's people (`9aa0eb1`).
   It never calls `set_pose`. Nothing in the world moves after it is created.
3. **What the world contains does not depend on any system's behaviour.** The spawner
   reads the people of one scene id from `experiments/paper/scenes.json`, which is
   generated from a fixed seed (default 0 in `scenes.py`) and committed before the
   captures run (ADR-0022). No system output and
   no drone position decides what is added or removed. This is the line between this
   harness and v0's teleport, which reacted to the drone and faked a rescue.
4. **"Never during a sample" is enforced by ordering.** A sample here is one scene's
   capture: fly to the viewpoint through the action layer, wait for a steady hover,
   save 3 frames (ADR-0023). `scripts/capture_scenes.sh` and `scripts/demo_scene.sh`
   run the spawner first and start the capture only if it exits with success
   (`capture_scenes.sh` records the scene as failed and skips the capture otherwise).
   Analysis then runs offline on the saved frame, so later world changes cannot affect
   it.
5. **No agent layer changes the world.** Within `src/`, only
   `experiment/spawn.py` calls the Gazebo `create`/`remove` services. No file in the
   five layers (`action`, `perception`, `reasoning`, `integration`, `learning`) runs
   the `gz` tool. The spawner is not an LLM tool.
6. **Relation to Phase 6.** This differs from the Phase 6 method ("via world
   generation"). It keeps the other half of the Phase 6 rule: no change during a
   mission ("not mid-mission teleporting"). The record does not state why run-time spawning was chosen over
   generating one world file per scene. Likely reason (inferred): the batch keeps the
   drone airborne between scenes (`capture_scenes.sh`), and a new world file would
   need a restart of the Gazebo server and PX4, which `docker/sim_entrypoint.sh` starts
   once with one world file.

## Alternatives considered

- **Move models during a mission in reaction to the drone** (v0, `c67057b`: survivor
  teleport with `set_pose` in `ros_to_gz_relay.py`, reset with `reset_survivor.sh`).
  Rejected by the rebuild: it fakes an outcome and was deleted (`docs/REBUILD_PLAN.md`).
- **Generate the world before each mission** (Phase 6 plan, `e345770`). Not used for
  the paper reproduction. The record does not state why; see Decision item 6 for the
  inferred reason. It remains the written plan for Phase 6.
- **Check for the models once, right after the `create` replies** (first spawner,
  `8f40761`). Replaced in `d13d753` because on the VM (virtual machine) only 1 of 13
  people existed at that moment.
- **Read an empty model list as an empty world** (spawner before `9aa0eb1`). Replaced
  after scene 32 was captured with scene 31's 9 people still present.
- Not evaluated: moving existing people with `set_pose` between samples instead of
  removing and re-creating them; resetting the whole world through a Gazebo world
  control service. The record does not show either being considered.

## Consequences

### Positive

- 44 scenes can be captured in one session without restarting Gazebo or PX4.
- A scene's content is fixed before any system runs, so no system can influence what
  it is tested on, and no change can be presented as a mission result.
- Static models and a strict order (spawn, verify, then capture) keep the scene still
  for the whole sample.
- Removing only `exp*` models leaves the world file's own objects and the drone alone.

### Negative and risks

- A world changed at run time is a second source of error. Scene 32 in run 1 showed
  it: a timed-out model list left 9 extra people in a sample. The exact-set check now
  stops this, but only after the fact for that run (it was recaptured).
- The rule is kept only by the order of steps in the scripts, not by a lock or a test. Someone
  running `spawn.py` by hand during a capture would break it, and nothing would detect
  it.
- The world changes while the drone hovers between scenes (it stays airborne,
  `capture_scenes.sh`). Spawned people appear wherever the scene file says, with no
  check in `spawn.py` that they are clear of the drone. The record does not report a problem from this.
- Likely risk (inferred): in a live mission, a world change would leave stale objects
  in the perception scene graph (ADR-0013) and the mission sighting log (ADR-0018). The
  rule avoids this only because nothing changes during a sample.
- The paper reproduction and the Phase 6 plan now use different methods to vary
  scenarios. A reader of `docs/REBUILD_PLAN.md` alone would not know this.

### Follow-ups

- **Phase 6 scenario runner** (not started): decide whether it reuses the run-time
  spawner (with the same "between missions only" rule) or generates world files as
  planned, and update `docs/REBUILD_PLAN.md` to match.
- **Live patrol with tracked IDs** (planned after the 2026-11-30 supervisor meeting,
  `docs/PAPER_REPRODUCTION.md`, "Closer to the paper"): a patrol is one long sample.
  Under this rule the scene must be set before the patrol starts and stay unchanged
  until it ends. Not yet designed.
- **Harder scenes** (`docs/PAPER_RESULTS.md`, "Next steps" item 1) change what a scene
  contains (and, for sitting people, would need a new posture in the spawner), not when
  the world changes, so they fit this rule.
- Possible check (not in the record): the capture step could verify the `exp*` model set
  again after the frames are saved.

## Verification

- `src/agentic_uav/test/test_experiment.py`:
  `test_model_list_failure_is_not_an_empty_world` (a failed `gz model --list` raises
  instead of reading as an empty world; `experiment_models` keeps only `exp*` names),
  `test_wait_for_models_that_appear_later`, `test_lying_sdf_is_centred_on_the_person`
  (the spawned SDF (Simulation Description Format) model is `<static>true</static>`).
- `src/agentic_uav/test/test_hajj_assets.py`:
  `test_spawner_uses_ihram_person_only_in_hajj_world`.
- On the VM: scene 1 spawned with 13/13 people (`docs/PAPER_REPRODUCTION.md`,
  "Status"); after the `9aa0eb1` fix, scene 32 was recaptured and re-analysed with
  `--only 32`.
- Not yet verified: no test checks that the world stays unchanged during a capture, and
  no test or script checks that agent layers never call Gazebo's world services (the
  claim in Decision item 5 rests on a code search).

## History

- 2026-11-03 (`c67057b`, `e345770`): v0 archived with its survivor teleport; the
  rebuild plan writes Phase 6 as "via world generation, not mid-mission teleporting".
- 2026-11-23 (`8f40761`): run-time spawner through `create`/`remove`, documented as
  "Scene setup between samples ... Nothing moves while a sample is captured".
- 2026-11-23 (`d13d753`): the spawner waits for queued models.
- 2026-11-23 (`9aa0eb1`): the spawner verifies the exact set of people (scene 32).
- 2026-11-30 (`c941abc`): the spawner takes the world from `PX4_GZ_WORLD` and picks the
  person model by world (ADR-0026).
