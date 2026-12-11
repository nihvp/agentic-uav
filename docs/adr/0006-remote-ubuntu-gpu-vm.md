# ADR-0006: Move from the Fedora aarch64 UTM VM to a remote Ubuntu x86_64 NVIDIA GPU VM; edit on the Mac, push, `git pull` and run on the VM

- **Status:** Accepted
- **Date:** 2026-11-15
- **Related:** ADR-0004 (the same pinned stack runs on both hosts), ADR-0005 (host scripts and the GPU overlay changed with the move), ADR-0007 (rendering problem found on the new host), ADR-0010 (PX4 parameters added for Fedora VM stalls), ADR-0014 (YOLO became possible), ADR-0016 and ADR-0024 (local models instead of the Gemini free tier)
- **Evidence:** `72bca1f`, `3269e40`, `c254e50`, `dde7834`, `23c9336`, `dbedd45`; `docs/REBUILD_PLAN.md` ("Move to the remote GPU VM (2026-11)"), `docs/RUN_GUIDE.md`, `scripts/run.sh`, `scripts/check_host.sh`, `compose.gpu.yaml`, `docker/agent.Dockerfile`, `.env.example`; removed `scripts/run_on_fedora.sh`

## Context

Terms used here: VM is a virtual machine. UTM is the virtualisation app on the Mac that
ran the first VM. aarch64 is 64-bit ARM (Apple Silicon); x86_64 is 64-bit Intel/AMD. GPU
is the graphics processor, VRAM its memory. LLM is a large language model. SITL is PX4
software-in-the-loop simulation. CUDA is NVIDIA's GPU computing platform. AnyDesk is a
remote-desktop app. RTL is PX4's return-to-launch mode. SDF (Simulation Description
Format) is the Gazebo world file format; an object's "SDF position" is where the world
file puts it.

From the rebuild on 2026-11-03 until 2026-11-15, Phases 0-2 and the Phase 3 work in
progress ran on a Fedora VM in UTM on the Mac. `docs/REBUILD_PLAN.md` describes it as "aarch64, ~4.8 GB RAM, no
usable GPU". The repository sat in a shared folder (`/mnt/utm-share/agentic-uav` on the
VM, `~/UTM-shared/UTM-Fedora/agentic-uav` on the Mac), so edits on the Mac appeared on
the VM at once.

Constraints recorded in that period:

- **Memory.** The Fedora run guide (at `72bca1f`) said to "Expect about 4.8 Gi total"
  and to close other apps if "available" was under ~3 Gi; `--headless` was the normal
  mode because it "saves a lot of CPU/RAM".
- **GPU.** The Phase 0 risk note: "UTM on Apple Silicon has weak GPU passthrough." The
  fallback was headless Gazebo with `LIBGL_ALWAYS_SOFTWARE=1` and a smaller camera.
  `compose.gpu.yaml` passed `/dev/dri` and the host DRI group ids, and Gazebo ran
  "headless or llvmpipe" (CPU software rendering).
- **Camera and perception.** The camera was cut to 640x360 at 10 Hz (`524ee48`), and
  the Fedora run guide called "About 2–3 Hz on this VM" normal for `/camera/image`.
- **No YOLO.** The colour detector was used "instead of YOLO, which would need torch in
  RAM" (`524ee48`: "no torch, so it fits the 4.8 GB VM"). The agent image used CPU-only
  torch.
- **Stalls.** "VM stalls tripped the PX4 offboard failsafe". `72bca1f` added
  `COM_OF_LOSS_T=3` and `COM_OBL_RC_ACT=5`, plus motion gating in perception
  (`max_yaw_rate: 0.15`).
- **LLM quota.** The Gemini free tier allowed "~5 requests/min and ~20/day per model, so
  1-2 missions a day with 12 s pacing between steps. Not enough to iterate on prompts."
- **Shared folder.** "`sed -i` fails on the VM's shared folder (it cannot create temp
  files)."

The checkpoint commit `72bca1f` (2026-11-15) states: "Phase 3 acceptance was not reached:
the Gemini free tier allows 1-2 missions a day."

## Decision

Development moves to a remote Ubuntu VM with an NVIDIA GPU, reached by AnyDesk. The record
gives its specification as: x86_64, 8 CPUs, 53 GiB RAM, 684 GB free disk, RTX 5070 Ti
(16 GB, Blackwell), driver 590 / CUDA 13.1, X11 desktop. Measured on 2026-11-16: Ubuntu
22.04, Docker 29 (`docker.io`) with `docker-compose-v2` and the NVIDIA Container Toolkit.

Workflow (`docs/RUN_GUIDE.md` section 2):

1. On the Mac: edit, commit, `git push` to GitHub.
2. On the VM: `git pull` in `~/Desktop/AgenticAI_Drones/agentic-uav` (path set in `c254e50`).
3. On the VM: `docker compose restart agent` for Python or `params.yaml` changes; restart
   with `--build` for Dockerfile, requirements or compose changes.
4. Bring findings back by committing them under `docs/` or pasting them into the chat.

Changes made for the move (`3269e40`):

- `scripts/run.sh` and `scripts/check_host.sh` replace `scripts/run_on_fedora.sh`.
  `check_host.sh` checks architecture, uid 1000, disk (~100 GiB needed), `nvidia-smi`,
  Docker, the compose plugin, the NVIDIA runtime, display and ports.
- `compose.gpu.yaml` reserves the NVIDIA GPU for `sim`, `agent` and `llm` (ADR-0005).
- The agent image installs CUDA 12.8 torch ("needed for Blackwell GPUs, e.g. RTX 50xx").
- A local `llm` service (Ollama) replaces the Gemini free tier; Gemini stays selectable.

The plan states: "The layer code and ROS interfaces do not change for the move. Only the
LLM adapter, container setup and docs do." The ground rule (no simulator ground truth,
no faked results) still holds.

## Alternatives considered

- **Stay on the Fedora VM.** Rejected because of the two limits the plan names ("Two
  limits stopped Phase 3 acceptance"): the LLM quota allowed 1-2 missions a day, and VM
  capacity caused failsafes, a slow camera and no YOLO.
- **GPU passthrough on the Fedora VM (`/dev/dri` plus group ids).** Tried in `e345770`
  (`/dev/dri`) and `45370ed` (group ids). The plan still records Gazebo as "headless or
  llvmpipe" on that VM.
- **Edit directly in the UTM shared folder.** The Fedora-era workflow. Replaced by git
  push and pull. The record does not state the reason. Likely reason (inferred): the new
  VM is remote (reached by AnyDesk), so there is no shared folder with the Mac.
- **vLLM instead of Ollama on the new VM.** Rejected in `docs/REBUILD_PLAN.md`: VRAM is shared
  with Gazebo, vLLM reserves a fixed fraction up front and is "tuned for throughput across many
  requests", while "this stack sends one request at a time".
- Not evaluated: the record shows no other remote hosts or cloud GPU services compared.

## Consequences

### Positive

- LLM calls are free and local, so missions can be repeated. Warm `llm_check` took 1.9 s
  per request with `qwen3:14b`.
- GPU rendering for the Gazebo server, after the fixes in ADR-0007. The commit message of
  `23c9336` reports the camera at 9.9 Hz (Fedora: 2-3 Hz).
- Enough memory for CUDA torch, so YOLO and `sentence-transformers` can run on the GPU
  (YOLO used in the paper reproduction, ADR-0014).
- The same images and pins work on both architectures (ADR-0004).

### Negative and risks

- Every change needs commit, push and pull; findings travel back by hand.
- The VM desktop (AnyDesk, X11) is not driven by the NVIDIA GPU. PX4's own Gazebo launch
  failed there, which forced ADR-0007.
- The 16 GB of VRAM is shared by Gazebo, YOLO and the LLM. This limits model size
  (ADR-0016, ADR-0024).
- Running the Gazebo window needs the AnyDesk desktop terminal. Over SSH,
  `scripts/run.sh` stops with "DISPLAY is not set" unless `--headless` is given.
- The Mac folder keeps its Fedora-era path (`~/UTM-shared/UTM-Fedora/agentic-uav`), which
  can mislead a reader about where the stack runs.

### Follow-ups

- The Fedora-era workarounds were kept "at first": `COM_OF_LOSS_T=3`, `COM_OBL_RC_ACT=5`,
  the 640x360 @ 10 Hz camera and motion gating. The plan says to measure, then restore
  PX4 defaults and a larger camera. `compose.yaml` still carries
  `TODO(remote VM): measure, then return to PX4 defaults if no stalls.` Not done.

## Verification

- `check_host.sh --gpu-test` passes on the VM (`docs/REBUILD_PLAN.md`, status 2026-11-16).
- Phase 1 re-check passed on the VM (`dbedd45`): takeoff to 5 m, `NavigateTo` (3, 4, 5)
  reached at 0.47 m, RTL accepted, no failsafes.
- Phase 2 re-check passed (`dbedd45`): survivor placed 0.33 m from its SDF position.
- `llm_check` PASS with `qwen3:14b` fully on the GPU (41/41 layers, ~10.6 GB with 16k context
  and q8 KV cache); first load ~150 s (`dde7834`).
- The paper reproduction (from 2026-11-23) ran on this VM: `docs/PAPER_REPRODUCTION.md`
  records the spawn, capture and vision checks "on the VM", and `docs/PAPER_RESULTS.md`
  lists the hardware as one RTX 5070 Ti 16 GB shared by Gazebo, YOLO and the LLM.
