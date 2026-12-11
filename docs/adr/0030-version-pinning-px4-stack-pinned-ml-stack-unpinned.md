# ADR-0030: Pin the PX4/ROS simulation stack by tag, but leave Python packages, torch, the Ollama image, LLM model tags and YOLO weights unpinned; result files record no versions

- **Status:** Accepted (partially implemented): the PX4/ROS side is pinned; pinning the Ollama image is planned in `.env.example` and not done; the record plans no other pins and no version recording
- **Date:** 2026-11-03
- **Related:** ADR-0004 (the pinned PX4, XRCE agent and `px4_msgs` versions), ADR-0005 (Docker Compose images; notes the `OLLAMA_TAG` risk), ADR-0014 (YOLOv11 weights), ADR-0015 and ADR-0016 (Ollama server and model tags; both list "pin `OLLAMA_TAG`"), ADR-0022 (the experiment that must be repeatable), ADR-0023 (resumable JSONL result files), ADR-0024 (local models only; notes that model tags can change), ADR-0025 (scoring reads the result files), ADR-0028 (result files stay on the VM), ADR-0029 (results also do not name the commit or branch)
- **Evidence:** `e345770`, `45370ed`, `3269e40`, `8f40761`, `6e941a8`, `48938b3`; `docker/sim.Dockerfile`, `docker/agent.Dockerfile`, `docker/agent-requirements.txt`, `.env.example`, `compose.yaml` (`llm` service), `src/agentic_uav_bringup/config/params.yaml` (`yolo.model`), `src/agentic_uav/agentic_uav/perception/detector.py` (`YoloDetector`), `src/agentic_uav/agentic_uav/experiment/analyse.py`, `src/agentic_uav/agentic_uav/experiment/score.py`, `src/agentic_uav/agentic_uav/experiment/spawn.py` (`FUEL_PERSON_URI`), `scripts/rerun_models.sh`, `.gitignore`, `docs/PAPER_RESULTS.md`

## Context

Terms used below: PX4 is the open-source autopilot (flight control software) that
runs in simulation; ROS 2 (Robot Operating System 2) is the message framework the agent
code uses; ML (machine learning) here means torch, YOLO (You Only Look Once, the person
detector) and the LLMs; CUDA is NVIDIA's GPU (graphics processing unit) computing
library; the VM (virtual machine) is the remote Ubuntu machine that runs the stack.

The end goal of the `paper-sim` branch is an experiment that others can repeat: 44
scenes, a YOLO-only baseline and vision LLM (large language model) systems, scored with
the paper's metrics (ADR-0022, ADR-0025). Repeating it means rebuilding the same
software. "Pinning" a dependency means fixing its exact version (a tag, a version number
or a content digest) so that a rebuild gets the same thing. A lower bound such as
`>=8.3` is not a pin: it accepts any later version.

The repository pins some inputs and not others. This was never written down as one
policy. ADR-0005, ADR-0015, ADR-0016 and ADR-0024 each mention the `OLLAMA_TAG` risk in
passing.

What each external input is fixed to (as of `925ecc4`):

| Input | Where | Fixed to | Pinned? |
|---|---|---|---|
| PX4 autopilot | `docker/sim.Dockerfile` `ARG PX4_TAG=v1.16.0` | git tag | Yes |
| Micro XRCE-DDS agent (PX4-to-ROS bridge) | `docker/sim.Dockerfile` `ARG XRCE_AGENT_TAG=v2.4.3` | git tag | Yes |
| `px4_msgs` (PX4 message definitions for ROS 2) | `docker/agent.Dockerfile` `ARG PX4_MSGS_BRANCH=release/1.16` | git branch, shallow clone | Partly: a branch, not a fixed commit |
| Base images | `FROM ubuntu:24.04`, `FROM ros:jazzy` | image tags, no digest | Partly |
| Gazebo Harmonic | installed by PX4's `Tools/setup/ubuntu.sh` (Dockerfile comment) | not set in this repo | No |
| ROS apt packages | `ros-jazzy-ros-gz-bridge`, `ros-jazzy-cv-bridge` | no version | No |
| torch, torchvision | `docker/agent.Dockerfile`: `pip3 install --no-cache-dir --index-url https://download.pytorch.org/whl/cu128 torch torchvision` | CUDA 12.8 build, no version | No |
| Agent Python packages | `docker/agent-requirements.txt`: `numpy>=1.26,<2`, `openai>=1.40`, `google-genai>=1.20`, `mcp>=1.2`, `sentence-transformers>=3.0`, `ultralytics>=8.3` | lower bounds (numpy also capped) | No |
| Ollama server | `compose.yaml` `ollama/ollama:${OLLAMA_TAG:-latest}`, `.env.example` `OLLAMA_TAG=latest` | `latest` | No |
| LLM weights | `LLM_MODEL=qwen3-vl:8b`; `scripts/rerun_models.sh` adds `gemma3:4b`, `qwen3-vl:8b-instruct` | Ollama model tags | No |
| YOLO weights | `params.yaml` `yolo.model: yolo11s.pt`; `analyse.py --yolo-model yolo11s.pt` | file name, "downloaded on first use"; `*.pt` is git-ignored | No |
| Embedding model (learning layer, not the experiment) | `vector_store.py` default `all-MiniLM-L6-v2` | model name | No |
| Person model | `spawn.py` `FUEL_PERSON_URI` (Gazebo Fuel "Standing person"); for the `hajj_sar` world `IHRAM_PERSON_URI = "model://ihram_person"`, a recoloured copy generated on the VM and git-ignored | URI without a version | No |
| Scene set | `experiments/paper/scenes.json` (seed 0, committed) | file in git | Yes |

How the unpinned inputs can change without a repo change:

- The `llm` service runs `ollama pull "$LLM_MODEL"` on every start (`compose.yaml`), and
  `scripts/rerun_models.sh` runs `ollama pull` for each model before analysing. The
  model behind a tag is whatever the tag points to at that moment.
- `scripts/run.sh` runs `docker compose up` with `--build` only when asked. An image
  rebuild installs whatever torch and Python package versions are current then.
- `ultralytics` fetches `yolo11s.pt` "on first use" (`detector.py` docstring).

What the results record. `analyse.py` writes one JSON line per scene with `scene_id`,
`system`, `frame`, `yolo.model` (the file name), `yolo.time_s`, the detections and, for
LLM systems, `llm.model` (the tag), `temperature`, `think`, `parse_ok`, timings and
token counts. `score.py` writes `summary.md` and `summary.json` with the metrics,
tests and per-sample values. Neither writes package versions, the torch or CUDA build,
the Ollama server version, a model digest, a hash of the YOLO weights, a timestamp or
the git commit. (The capture step's `meta.json` does record `captured_at`.) The result
files themselves are git-ignored (`experiments/*/results*/`), so the numbers survive
in the repository only as copied into `docs/PAPER_RESULTS.md`.

## Decision

1. **Pin the simulation stack by tag.** PX4 `v1.16.0`, the XRCE agent `v2.4.3` and
   `px4_msgs` `release/1.16` are build arguments in the Dockerfiles, set in the
   rebuild skeleton (`e345770`). The Dockerfile comment states the rule: "px4_msgs must
   match the PX4 version running in the sim container." `docs/REBUILD_PLAN.md` puts it
   as "versions pinned to the PX4 tag". Details are in ADR-0004.
2. **Give Python packages lower bounds only.** The one upper bound is `numpy<2`,
   because "Ubuntu 24.04's cv_bridge is built against NumPy 1.x"
   (`docker/agent-requirements.txt`).
3. **Install torch unversioned from the CUDA 12.8 index** (`3269e40`), "needed for
   Blackwell GPUs, e.g. RTX 50xx". The index is fixed; the torch version is not.
4. **Run the Ollama image at `latest` for now**, with the intent to pin it later:
   "Pin the Ollama image once a version works (docker compose exec llm ollama -v)."
   (`.env.example`, `3269e40`).
5. **Select LLMs and YOLO weights by name**: Ollama tags (`qwen3-vl:8b`, `gemma3:4b`,
   `qwen3-vl:8b-instruct`) and the Ultralytics file name `yolo11s.pt` (`8f40761`).
6. **Record model names, not versions, in results.** The analysers store the model tag
   and YOLO file name per record (`6e941a8`); no step records software versions.

For the PX4 side the record gives one reason: `px4_msgs` "must match the PX4 version
running in the sim container" (`docker/agent.Dockerfile`). The record does not state
why the Python packages, torch, the Ollama image and the models are left unpinned, nor
why results record no versions.

## Alternatives considered

- **v0's approach.** The v0 `requirements.txt` (`8786d3f`) also used lower bounds
  (`ultralytics>=8.3.0`, `mcp>=1.0.0`, `sentence-transformers>=2.2.0`). The rebuild
  kept the same style.
- **CPU-only torch.** The skeleton (`e345770`) installed the requirements with the
  `whl/cpu` index as an extra index; `45370ed` moved torch into its own layer, installed
  from the `whl/cpu` index, on the Fedora VM. `3269e40` replaced it with the CUDA 12.8
  index for the NVIDIA GPU VM. None of these pinned a torch version.
- **Pin the Ollama image.** Planned in `.env.example` since `3269e40` ("once a version
  works"); not done as of `925ecc4`, although the stack has run on the VM since
  2026-11-16.
- Not evaluated: a lock file or `==` versions for Python packages, image digests,
  Ollama model digests, a committed or checksummed YOLO weights file under `/data`
  (the `params.yaml` comment allows "a path under /data"), or writing versions into the
  result files. The record does not show any of these being considered.

## Consequences

### Positive

- The PX4, XRCE agent and `px4_msgs` versions match, which the two containers need to
  exchange messages. The same pins built and flew on aarch64 and x86_64 (ADR-0004).
- Lower bounds let the image pick up fixes and new GPU support without edits. The run
  guide's fix for "CUDA error in agent (`no kernel image`)" is a rebuild with `--build`.
- The scene set, the captured frames and the prompts are fixed, so a re-analysis of
  the same captures with the same model is comparable within one VM setup.

### Negative and risks

- A later image rebuild or model pull can change results with no change in git.
  Nothing would show it: the result files store no versions or digests.
- The results reported in `docs/PAPER_RESULTS.md` cannot be tied to an Ollama version,
  a model digest, an `ultralytics` or torch version, or a commit. The thinking-model
  results were committed on 2026-11-23 and 2026-11-24 (`9aa0eb1`, `1f2cfc3`, `9dba7c5`)
  and the `gemma3:4b` and `qwen3-vl:8b-instruct` results on 2026-11-30 (`25cc155`). The
  record does not show whether any of these versions changed in between.
- YOLO timings (the baseline's processing time) and LLM timings depend on the torch,
  CUDA and Ollama builds, which are not recorded.
- `px4_msgs` follows a branch, so a rebuild can get newer message definitions than
  before, even though `PX4_TAG` is fixed. ADR-0004 calls the versions "pinned at build
  time"; for `px4_msgs` this holds only per build.
- Gazebo Harmonic's exact version comes from PX4's setup script and the apt
  repositories at build time; the repo does not set it.

### Follow-ups

- Pin `OLLAMA_TAG` once a version works (`.env.example`; also listed in ADR-0015 and
  ADR-0016).
- Open questions this ADR raises (not in the record): pin or lock the Python packages
  and torch; pull models by digest or record their digest; keep `yolo11s.pt` under
  `/data` with a checksum; have `analyse.py` write the Ollama version, model digest,
  package versions and git commit into each result file or into `summary.json`.

## Verification

- `grep -n -iE 'version|digest' src/agentic_uav/agentic_uav/experiment/analyse.py
  src/agentic_uav/agentic_uav/experiment/score.py` finds nothing (checked 2026-12-11).
- `docs/PAPER_RESULTS.md` reports repeatability for one setup only: "a second run of
  the same model on the same frames gave the same verdict on 43 of 44 scenes". This
  is a same-versions check, not a check across versions.
- No unit test covers versions. `src/agentic_uav/test/test_analyse.py` checks reply
  parsing, output normalisation, the rule baseline, the prompt and resuming; nothing
  checks what the records say about versions.
- Not yet verified: whether a fresh image build and model pull today reproduce the
  numbers in `docs/PAPER_RESULTS.md`.

## History

- 2026-11-01: v0 uses lower bounds only (`8786d3f`).
- 2026-11-03: rebuild skeleton pins PX4 `v1.16.0`, XRCE agent `v2.4.3` and `px4_msgs`
  `release/1.16`; Python packages get lower bounds (`e345770`). Torch moved to its own
  layer from the CPU index (`45370ed`).
- 2026-11-15: CUDA 12.8 torch, `openai>=1.40`, the Ollama service with
  `OLLAMA_TAG=latest` and the note to pin it (`3269e40`).
- 2026-11-23: `yolo11s.pt` and `qwen3-vl:8b` become the defaults (`8f40761`); result
  records store model names only (`6e941a8`).
- 2026-11-30: `scripts/rerun_models.sh` pulls `gemma3:4b` and `qwen3-vl:8b-instruct` by
  tag before analysing (`48938b3`).
