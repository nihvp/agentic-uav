# ADR-0026: Add a Hajj-style world (procedural sand, white-clad people) for closer fidelity to the paper

- **Status:** Accepted, amended 2026-11-30 (`ihram_person` recolours only clothing). Built; captures in this world are pending.
- **Date:** 2026-11-30
- **Related:** ADR-0022 (same scene set and spawner), ADR-0023 (capture into a separate directory), ADR-0004 (Gazebo Harmonic and PX4 SITL, software-in-the-loop simulation), ADR-0005 (Compose services and mounts), ADR-0011 (heading calibration tied to the world's location), ADR-0025 (scoring of the future Hajj captures)
- **Evidence:** commits `c941abc`, `727144a`; files `src/agentic_uav_bringup/worlds/hajj_sar.sdf`, `scripts/make_sand_ground.py`, `src/agentic_uav_bringup/worlds/models/sand_ground/`, `src/agentic_uav/agentic_uav/experiment/make_ihram_person.py`, `src/agentic_uav/agentic_uav/experiment/spawn.py`, `src/agentic_uav_bringup/launch/agent.launch.py`, `docker/sim_entrypoint.sh`, `compose.yaml`, `scripts/capture_scenes.sh`, `.gitignore`, `src/agentic_uav/test/test_hajj_assets.py`, `docs/PAPER_REPRODUCTION.md`

## Context

The paper's scenes show a Hajj crowd: pilgrims in white ihram clothing in an open
desert. The first reproduction used the grey `search_and_rescue` world and the generic
Fuel "Standing person" model. `docs/PAPER_REPRODUCTION.md` listed the appearance
difference ("appearance differs; report it"), and `docs/PAPER_RESULTS.md` lists
"Different people: generic Gazebo person models, not a Hajj crowd" as a limitation.

After the 2026-11-30 supervisor meeting the plan became: (A) make the simulation the
paper's (desert world, white-clad pilgrims, live patrol, executed land-and-deploy and
email alert), then (B) add measured improvements. This ADR covers A2, the world.

Constraints:

- The scenes put people on a flat `z = 0` ground (ADR-0022); the ground must stay flat
  where people stand and the drone lands.
- The heading calibration of PX4 (the flight controller software), `EKF2_MAG_DECL`, depends on the world's location
  (ADR-0011).
- Gazebo camera topics carry the world name; the bridge config is written for
  `search_and_rescue`.
- The grey-world captures and results must be kept.

## Decision

**World `hajj_sar.sdf`** (select with `PX4_GZ_WORLD=hajj_sar`): same physics, plugins and
geographic location (latitude 47.397971, longitude 8.546164) as `search_and_rescue.sdf`,
so the heading calibration still holds. A warm directional sun and sky. The ground is
`model://sand_ground`, named `ground_plane`.

**Procedural sand ground** (`scripts/make_sand_ground.py`, numpy and pillow, no external
assets; output committed under `worlds/models/sand_ground/`):

- a 300 x 300 m visual mesh on a 5 m grid, flat (`z = 0`) over the operating area
  x -15 to 75 m, y -65 to 25 m, which covers home (0, 0) and the experiment site
  (30, -20); dunes up to 3 m rise over 25 m outside it, only for the view;
- a seamless 8 x 8 m texture tile (1024 px): albedo plus a normal map that gives wind
  ripples and soft facets without moving the ground;
- a flat collision plane, so the scenes' `z = 0` ground stays exact.

**White-clad person `ihram_person`** (`experiment/make_ihram_person.py`):

- downloads the same Fuel "Standing person" the spawner used (same mesh, size and origin,
  so standing and lying poses are unchanged);
- recolours **clothing textures only** to off-white `(238, 236, 230)`, keeping shading.
  Since `727144a` a texture is recoloured only if it is not a normal map, its file name
  does not suggest hair, eyes, skin, head or face, and at least 30 % of its pixels look
  like fabric (blue denim or light fabric). Skin, hair and eyes are left alone;
- rewrites every mesh and texture reference to the local copy (`model://ihram_person/...`);
- is **generated on the VM (the remote virtual machine that runs the stack), not committed** (`.gitignore`: "derived from a Fuel model");
  it writes `preview.png` (before | after) for a visual check.

**World-aware plumbing:**

- `docker/sim_entrypoint.sh` adds `/worlds/models` to `GZ_SIM_RESOURCE_PATH`, so
  `model://` URIs (resource addresses) resolve in the server and the GUI (graphical
  user interface).
- `compose.yaml` passes `PX4_GZ_WORLD` to the agent container.
- `agent.launch.py` rewrites the bridge topics from `/world/search_and_rescue/` to
  `/world/<world>/` into a temp copy of `gz_bridge.yaml` when another world runs.
- `spawn.py` defaults `--world` to `PX4_GZ_WORLD` and picks the person by world:
  `model://ihram_person` in `hajj_sar`, the Fuel model elsewhere (`--person-uri`
  overrides).
- `CAPTURES=captures_hajj scripts/capture_scenes.sh` writes to
  `experiments/paper/captures_hajj/`, so the grey-world captures are kept.

## Alternatives considered

- **Keep the grey world with generic people.** Kept as the default
  (`search_and_rescue`) and for the reported results; the Hajj world is an addition.
- **First `ihram_person` recolour** (`c941abc`): everything that was not skin or hair
  became off-white. Replaced the same day by `727144a`, which recolours only clothing
  textures and skips normal maps, hair and eyes. The record does not state what
  triggered the change. Likely reason (inferred): the first mask defined cloth as
  "not skin and not dark", so a bluish normal map or eye texture would also have been
  whitened; the new tests check exactly those cases.
- **Committing the generated person model.** Not done; `.gitignore` says it is derived
  from a Fuel model and is regenerated on each machine.
- Not evaluated: ready-made desert or crowd assets. The record does not show any being
  considered; the sand generator states "no external assets".

## Consequences

### Positive

- Scenes look closer to the paper (sand, white clothing) with the same scene set,
  viewpoints and scoring, so grey and Hajj results can be compared directly.
- Same location means no new heading calibration.
- The flat collision plane and flat operating area keep the scene geometry exact.

### Negative and risks

- The person model is still the generic Fuel mesh with white textures, not ihram
  garments.
- `ihram_person` depends on downloading from Fuel on each new machine; if the Fuel model
  changes, the recolour heuristics (colour ranges, file names) may misfire. The preview
  must be checked by eye.
- The committed sand mesh (`sand_ground.obj`) is large (18,364 lines in `c941abc`).
- A world name other than `search_and_rescue` relies on a text replacement in the
  launch file.
- Risk (not stated in the record): people in white on light sand may be harder for YOLO
  (the object detector) and the vision models to see. Not measured yet.

### Follow-ups

- Run the VM steps in `docs/PAPER_REPRODUCTION.md` ("A2. Hajj world"): generate
  `ihram_person` and check `preview.png`, start with `PX4_GZ_WORLD=hajj_sar`, spawn and
  capture scene 1 into `captures_hajj`, then all scenes, analyse and score.
- The rest of plan A: live patrol with tracked identities (IDs), a Detection Report page, executed
  land-and-deploy plus email alert.

## Verification

- `src/agentic_uav/test/test_hajj_assets.py`:
  `test_rewrite_points_fuel_references_at_local_copy`,
  `test_recolour_whitens_clothes_keeps_skin_and_hair`,
  `test_cloth_mask_keeps_dark_denim_as_cloth`,
  `test_spawner_uses_ihram_person_only_in_hajj_world`,
  `test_normal_maps_and_named_non_cloth_textures_are_kept`,
  `test_localise_refs_points_mesh_and_textures_at_local_files`.
- In the simulator: not yet verified. The repository records no Hajj-world spawn,
  capture or result; `docs/PAPER_RESULTS.md` reports only grey-world captures.

## History

- 2026-11-30 (`c941abc`): `hajj_sar` world, procedural sand ground, `ihram_person`
  generator, world-aware bridge, spawner and capture directory.
- 2026-11-30 (`727144a`): recolour only clothing textures (skip normal maps, hair, eyes)
  and point every mesh and texture reference at the local copy.
