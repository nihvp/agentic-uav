# ADR-0014: Detect with a labelled HSV colour detector for the coloured stand-ins and YOLOv11s for people, chosen by parameter; every detection names its source

- **Status:** Accepted, amended 2026-11-23 (`YoloDetector` and `+`-joined detectors added; the `detector` value in `params.yaml` changed from `color` to `color+yolo`)
- **Date:** 2026-11-03
- **Related:** ADR-0002 (no faked results; mocks must be labelled), ADR-0006 (the move to the GPU VM made torch and YOLO possible), ADR-0013 (the scene graph these detections feed), ADR-0022 (YOLO is the paper's rule-based baseline), ADR-0025 (scoring of the YOLO baseline), ADR-0026 (Hajj world with white-clad people)
- **Evidence:** `8786d3f` (v0 `YOLODetector`), `e345770`, `524ee48`, `3269e40`, `8f40761`; `src/agentic_uav/agentic_uav/perception/detector.py`, `src/agentic_uav/agentic_uav/perception/perception_node.py`, `src/agentic_uav/agentic_uav/perception/scene_graph_builder.py` (`_derive_attributes`), `src/agentic_uav_bringup/config/params.yaml` (`detector`, `yolo.model`, `yolo.confidence`), `src/agentic_uav_bringup/worlds/search_and_rescue.sdf`, `docker/agent.Dockerfile`, `docker/agent-requirements.txt`, `src/agentic_uav/test/test_perception.py`, `src/agentic_uav/test/test_experiment.py`, `docs/REBUILD_PLAN.md` (Phase 2, "Move to the remote GPU VM"), `docs/PAPER_RESULTS.md`

## Context

Terms: HSV is the hue-saturation-value colour space. YOLO ("You Only Look Once") is a
family of neural-network object detectors. YOLOv11 is the version from the Ultralytics
library, and `yolo11s.pt` is its small model. COCO is the dataset whose classes
(e.g. `person`) these models detect. torch is the PyTorch library YOLO needs. VM means
virtual machine. SITL means software-in-the-loop simulation.

The `search_and_rescue` world uses solid-coloured shapes as stand-ins. The survivor is
an orange cylinder, the fire a red cone, the landing pad a blue pad, and the debris grey
on grey. A COCO detector does not recognise them. The world file has a TODO to replace
the survivor with a Fuel person model so that YOLO `person` could detect it.

The Phase 2 plan allowed two kinds of detector for non-person objects: "either a
fine-tuned model or simple, honest colour/shape detectors clearly labelled as such".
In Phase 2 the stack ran on a Fedora VM with about 4.8 GB of RAM. Loading torch for
YOLO did not fit (`524ee48`: "no torch, so it fits the 4.8 GB VM").

v0 (branch `archive/v0`) had a `YOLODetector` (`yolo11n.pt`, confidence 0.35). If YOLO
failed to load, or inference raised an error, it logged a warning and switched to a
"high-fidelity synthetic perception engine": RGB thresholds that returned
`fire_hazard` at a fixed 0.89 confidence and `landing_zone` at 0.94. Nothing in the
detections said which path produced them.

The paper reproduction (branch `paper-sim`, from 2026-11-23) needs real person
detection. The paper's rule-based system is YOLOv11; `docs/PAPER_REPRODUCTION.md` maps
it to YOLOv11 (`ultralytics`), class `person`. By then the stack ran on the GPU VM with
CUDA torch in the agent image (`3269e40`).

## Decision

`detector.py` defines one interface, `detect(bgr) -> [{"bbox", "label", "confidence",
"source"}]`, with these implementations:

- **`ColorDetector`** (`source: "color"`). An HSV threshold detector for the stand-ins.
  Its docstring says it "is not object recognition". The classes are `survivor` (hue
  12-22), `fire_hazard` (hue 0-10 and 172-179) and `landing_zone` (hue 100-120,
  saturation ≥ 100). Survivor and fire need saturation ≥ 120; all classes need value
  ≥ 50. The hues were
  measured from Gazebo-rendered frames, not taken from the SDF colours (fire 6-8,
  survivor 15-17). The mask gets a 3×3 morphological opening. Blobs smaller than
  0.05 % of the image are ignored. Confidence = min(0.95, 0.5 + 0.5 × fill), where fill
  is the share of the box the blob covers. The docstring calls it "a crude 'how
  blob-like' score".
- **`YoloDetector`** (`source: "yolo"`). Ultralytics YOLO with `yolo.model:
  yolo11s.pt` and `yolo.confidence: 0.25`. It keeps only the requested COCO classes
  (default `person`) and uses COCO label names. The model loads on the first frame, so
  importing the module needs no torch. It runs on the GPU when one is visible.
- **`NullDetector`**, which detects nothing.
- **`CompositeDetector`**, which runs several detectors on the same frame and joins
  their outputs.

`make_detector(name)` takes `none`, `color`, `yolo`, or a `+`-joined list. Any other
name raises `ValueError`. `perception_node` reads the `detector` parameter. Its default
in the code is still `color`; the value set in `params.yaml` is `color+yolo`. The scene graph adds `detector:<source>` to
every node it builds from a detection. The reasoning prompt says that
`detector:color` means a solid-colour detector.

## Alternatives considered

- **YOLO for `person` from the start (REBUILD_PLAN Phase 2 plan; the skeleton
  `e345770` had `detector: none   # Phase 2: yolo`).** Postponed in `524ee48`: torch
  would not fit in the Fedora VM's RAM. Added on 2026-11-23 (`8f40761`) once the
  GPU VM had CUDA torch.
- **v0 `YOLODetector` with a synthetic fallback.** Deleted in the rebuild (`e345770`
  removes `yolo_detector.py`). The REBUILD_PLAN deleted-files list does not name it.
  Likely reason (inferred): it conflicts with the plan's rule that nothing "returns
  canned success", and its fixed confidences and unlabelled origin are what the
  `source` field now prevents.
- **v0 COCO-to-domain label mapping (`person` → `survivor`, `car` → `vehicle`, ...).**
  Not carried over. `YoloDetector` keeps COCO names. The record does not state the
  reason.
- **A fine-tuned model for fire, debris and landing pad.** Named as an option in the
  Phase 2 plan. The record shows no attempt.
- **`yolo11n.pt` at 0.35 (v0) vs `yolo11s.pt` at 0.25 (now).** The record does not
  state why the size and threshold changed.
- **`detector: color` alone (the `params.yaml` value from 2026-11-03 to 2026-11-23).**
  Replaced by `color+yolo` in `8f40761` ("params default to color+yolo"). The commit
  does not state the reason. Likely reason (inferred): the stand-ins and real people
  are then both detected.

## Consequences

### Positive

- The colour detector needs no model weights or torch. It ran on the 4.8 GB VM.
- Every detection, and every scene-graph node built from it, says which detector made
  it. The LLM and the mission traces can tell colour blobs from recognised people.
- YOLO can be swapped (`yolo.model`, a weights name or a path under `/data`) or
  switched off without code changes.
- The same `YoloDetector` class is the rule-based baseline in the paper reproduction
  (`experiment/analyse.py`). The live and offline paths therefore share one detector.

### Negative and risks

- `ColorDetector` works only for this world's colours. Debris (grey on grey) is not
  detected. Any orange, red or blue object of the right size becomes a `survivor`,
  `fire_hazard` or `landing_zone`.
- Labels differ by detector: colour gives `survivor`, YOLO gives `person`. The scene
  graph's `priority:high` attributes and its `threatens` edges are written only for
  `survivor`. The prompt still describes only the colour detector. Association is by
  label (ADR-0013), so one object seen by both detectors would become two tracks.
  (Inferred from the code; the record shows no live run with both detectors.)
- In the Hajj world (white-clad people, ADR-0026) the colour detector has no class for
  white clothing, so only YOLO can find people there (inferred from the code; not
  measured).
- Ultralytics downloads `yolo11s.pt` on first use unless a local path is given (the
  `params.yaml` comment and the `YoloDetector` docstring say so). A first run therefore
  needs network access (inferred).

### Follow-ups

- `search_and_rescue.sdf`: `TODO(Phase 2): replace with a Fuel person model so YOLO
  "person" can detect it.`
- The record has no measurement of the live perception node with `detector: yolo` or
  `color+yolo` (frame rate, placement error).

## Verification

- `src/agentic_uav/test/test_perception.py::test_color_detector_finds_world_colours_and_ignores_grey`:
  finds survivor, both fire shades and the pad in a synthetic frame. The box is exact,
  every `source` is `color`, and a plain grey frame gives nothing.
- `src/agentic_uav/test/test_experiment.py::test_yolo_keeps_only_requested_classes`
  (with a fake YOLO backend: keeps `person`, drops `car`, `source: "yolo"`) and
  `::test_make_detector_composites`.
- SITL with `detector: color`, hover at (3, 4, 5): survivor placed 0.3-0.5 m from its
  SDF position (Phase 2), 0.18 m after the heading fix (`docs/REBUILD_PLAN.md`).
- `YoloDetector` offline, on the 44 saved paper frames (`docs/PAPER_RESULTS.md`): it
  found people in 44/44 frames, with mean confidence 0.899, mean time 0.018 s per
  sample, and a mean absolute count error of 0.36. In scene 1 it found 12 of 13 people.
- Not yet verified: YOLO inside the live `perception_node` during a mission.

## History

- 2026-11-01 (`8786d3f`): v0 `YOLODetector` (`yolo11n.pt`) with a synthetic colour
  fallback and COCO-to-domain label mapping.
- 2026-11-03 (`e345770`): rebuild skeleton deletes `yolo_detector.py`; `detector.py`
  holds the interface and `params.yaml` sets `detector: none   # Phase 2: yolo`.
- 2026-11-03 (`524ee48`): `ColorDetector` added, `detector: color`, every node tagged
  `detector:color`; YOLO postponed for lack of RAM.
- 2026-11-23 (`8f40761`): `YoloDetector`, `CompositeDetector` and `+`-joined names
  added; `params.yaml` sets `detector: color+yolo`, `yolo.model: yolo11s.pt`,
  `yolo.confidence: 0.25`.
