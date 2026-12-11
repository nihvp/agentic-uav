# ADR-0005: Run everything with Docker Compose: `sim`, `agent` and `llm` services on host networking, with an NVIDIA overlay added by `scripts/run.sh`

- **Status:** Accepted, amended 2026-11-15 (`llm` service, NVIDIA overlay and `scripts/run.sh` replace `/dev/dri` and `scripts/run_on_fedora.sh`), 2026-11-16 (`llm` preload and health check; EGL changes to the `sim` overlay), 2026-11-23 (`experiments/` and package mounts for the paper reproduction) and 2026-11-30 (`PX4_GZ_WORLD` passed to `agent`)
- **Date:** 2026-11-03
- **Related:** ADR-0004 (what the images contain), ADR-0006 (the host the stack runs on), ADR-0007 (the `sim` part of the GPU overlay), ADR-0010 (PX4 parameters passed as `PX4_PARAM_*` variables), ADR-0016 and ADR-0024 (the model the `llm` service serves), ADR-0020 (vector store kept in the `agent-data` volume), ADR-0026 (the world that `PX4_GZ_WORLD` selects for `agent`)
- **Evidence:** `e345770`, `45370ed`, `524ee48`, `3269e40`, `bb5dd1a`, `926c94b`, `dde7834`, `e5d4cd8`, `8f40761`, `c941abc`; `compose.yaml`, `compose.gpu.yaml`, `scripts/run.sh`, `scripts/check_host.sh`, `docker/sim.Dockerfile`, `docker/agent.Dockerfile`, `docker/agent_entrypoint.sh`, `docker/sim_entrypoint.sh`, `.env.example`, `docs/RUN_GUIDE.md`

## Context

Terms used here: Docker Compose starts several containers from one YAML file; each
entry is a "service". PX4 is the flight controller software; SITL (software-in-the-loop)
runs it on a computer against a simulated vehicle. XRCE-DDS is the bridge that carries
PX4 topics to ROS 2 (Robot Operating System 2). DRI (Direct Rendering Infrastructure,
`/dev/dri`) is the Linux device path for GPU (graphics processing unit) access. EGL is
the interface that lets a program render on the GPU without a window.

The stack has three very different parts. The simulator needs PX4 built from source
plus Gazebo (ADR-0004). The agent needs ROS 2 Jazzy, `px4_msgs`, PyTorch and the
project's Python package. The LLM (large language model) needs a model server and
several GB of model weights. All three must talk to each other with low setup cost, and
the host machine changed during the project (ADR-0006).

v0 (`archive/v0`) already ran in Docker Compose, but as a single `privileged` container
with `network_mode: host` and `/dev/dri` passed through.

## Decision

The whole stack runs with Docker Compose (project name `agentic-uav`) as three services.
`scripts/run.sh` is the normal way to start it.

| Service | Image | Contents |
|---------|-------|----------|
| `sim` | `agentic-uav/sim:px4-1.16`, built from `docker/sim.Dockerfile` | PX4 SITL, Gazebo Harmonic, Micro XRCE-DDS Agent |
| `agent` | `agentic-uav/agent:jazzy`, built from `docker/agent.Dockerfile` | ROS 2 Jazzy nodes for all layers and the camera bridge; `depends_on: [sim]` |
| `llm` | `ollama/ollama:${OLLAMA_TAG:-latest}` | Ollama with an OpenAI-compatible API on `127.0.0.1:11434/v1` |

Shared settings (the `x-host` anchor): `network_mode: host`, `ipc: host`,
`shm_size: 2gb` on every service.

Connections between containers:

- PX4 reaches ROS 2 through the XRCE agent on UDP port 8888 (`MicroXRCEAgent udp4 -p 8888`).
- Gazebo and the camera bridge use gz-transport with `GZ_IP: 127.0.0.1` and
  `GZ_PARTITION: agentic_uav` on both `sim` and `agent`. The comment gives the reason:
  gz-transport only connects processes in the same partition, the default partition is
  `<hostname>:<user>`, and the two containers run as different users (`524ee48`).
- `agent` and `llm` both read `LLM_MODEL` (default `qwen3-vl:8b` since `8f40761`), so
  `reasoning_node` asks for the model the server loaded. `LLM_CONTEXT` (default 16384)
  sets both `OLLAMA_CONTEXT_LENGTH` and the agent's warning threshold.
- `PX4_GZ_WORLD` (default `search_and_rescue`) is passed to `sim` and, since `c941abc`, to
  `agent`, because the camera bridge topics carry the world name.

Mounts and rebuild-on-start:

- `./src` is mounted into `agent` at `/ws/src`. With `REBUILD_ON_START=1` (the default),
  `docker/agent_entrypoint.sh` runs `colcon build --symlink-install` on every start, "so
  new files and interfaces are picked up". Python and `params.yaml` changes then need only
  `docker compose restart agent` (`docs/RUN_GUIDE.md`).
- `sim` mounts the worlds read-only (`/worlds`) and its own entrypoint script, "so
  entrypoint changes apply without rebuilding the image" (`45370ed`).
- Since `8f40761`, `sim` mounts `./src/agentic_uav` read-only at `/opt/agentic_uav` with
  `PYTHONPATH` set, so the scene spawner runs there, and both `sim` and `agent` mount
  `./experiments` read-write.
- Named volumes: `agent-data` at `/data` (mission traces in `/data/missions`, the
  vector store in `/data/memory.jsonl`, per `params.yaml`) and `ollama-models` at
  `/root/.ollama` (model weights). Both survive `docker compose down` (`docs/RUN_GUIDE.md`
  section 10).
- Containers run as uid 1000 (`px4` in `sim`, `ubuntu` in `agent`) to match the host
  user. `scripts/check_host.sh` warns otherwise.

GPU overlay: `compose.gpu.yaml` reserves the NVIDIA GPU for all three services
(`deploy.resources.reservations.devices`, `driver: nvidia`, `count: all`). `sim` gets
`NVIDIA_DRIVER_CAPABILITIES: all` and the EGL vendor file (ADR-0007); `agent` gets
`compute,utility`. `scripts/run.sh` adds the overlay only when `docker info` lists an
`nvidia` runtime. Otherwise it prints a notice and sets `LIBGL_ALWAYS_SOFTWARE=1`.

`scripts/run.sh` options: `--build`, `--headless`, `--software-gl`, `--sim-only`,
`--no-llm`. `AGENT_LAUNCH_ARGS` turns layers off (e.g. `reasoning:=false`). Settings live
in a git-ignored `.env`, copied from `.env.example`.

The `llm` service pulls `LLM_MODEL` on first start, then loads it with one prompt
("Reply with OK."), and only reports healthy once `ollama ps` lists it. It keeps the model
in memory (`OLLAMA_KEEP_ALIVE: "-1"`), with `OLLAMA_FLASH_ATTENTION: "1"` and
`OLLAMA_KV_CACHE_TYPE: q8_0`.

The record does not state why host networking or `ipc: host` was chosen. Likely reason
(inferred): DDS discovery, the XRCE agent, gz-transport and Ollama then all meet on
`127.0.0.1` with no port mapping, which the `GZ_IP` and `OLLAMA_HOST` values rely on.

## Alternatives considered

- **One privileged container (v0).** Replaced by separate `sim` and `agent` images in
  `e345770`. The record does not state why the split was made.
- **GPU through `/dev/dri` (Fedora VM, `e345770` and `45370ed`).** `compose.gpu.yaml` mapped
  `/dev/dri` into `sim` and added the host's DRI group ids, set by
  `scripts/run_on_fedora.sh`. Replaced on 2026-11-15 (`3269e40`) by the NVIDIA device
  reservation for the new host (ADR-0006).
- **Gemini over the internet instead of an `llm` service.** Used up to `72bca1f`; replaced
  by the local `llm` service in `3269e40`. Gemini stays selectable in `params.yaml`
  (ADR-0015).
- Not evaluated: the record shows no comparison with running the stack without
  containers, or with other orchestrators.

## Consequences

### Positive

- One command (`scripts/run.sh`) starts the stack on a host with Docker (it needs
  `DISPLAY` unless `--headless` is given); GPU use is automatic when the NVIDIA runtime
  exists.
- Code and parameter changes need only an `agent` restart, not an image build.
- Mission traces, the vector store and model downloads survive restarts.

### Negative and risks

- Host networking means ports are shared with the host. `scripts/check_host.sh` checks
  that 8888/udp and 11434/tcp are free; a host Ollama blocks the `llm` service
  (`docs/RUN_GUIDE.md` troubleshooting).
- Restarting `agent` in flight stops offboard setpoints and triggers the PX4 failsafe.
  The run guide forbids it.
- Rebuilding the workspace on every start adds start-up time.
- `OLLAMA_TAG` defaults to `latest`, so the LLM server version can change between pulls.
- The overlay is used only by `scripts/run.sh`. A plain `docker compose up` runs
  without the GPU.

### Follow-ups

- `.env.example`: "Pin the Ollama image once a version works."
- `compose.yaml` TODO: measure VM stalls, then return `COM_OF_LOSS_T` and `COM_OBL_RC_ACT`
  to PX4 defaults (ADR-0010).

## Verification

- The stack was started this way on the Fedora VM (Phases 0-2) and on the remote VM
  (`dbedd45`: Phase 1 and 2 re-checks pass).
- `scripts/check_host.sh --gpu-test` passed on the VM (`docs/REBUILD_PLAN.md`, status
  2026-11-16).
- `llm_check` passed from inside the `agent` container: 1.9 s per warm request, first load
  ~150 s, which led to the preload and the "healthy once loaded" check (`dde7834`).
- No automated test covers the compose files.

## History

- 2026-11-03 (`e345770`): `sim` and `agent` services, host networking, `./src` mount,
  `agent-data` volume, `REBUILD_ON_START`, `/dev/dri` overlay, `scripts/run_on_fedora.sh`.
- 2026-11-03 (`45370ed`): `GZ_IP`, `PX4_PARAM_*`, mounted sim entrypoint, `AGENT_LAUNCH_ARGS`,
  DRI group ids.
- 2026-11-03 (`524ee48`): shared `GZ_PARTITION`.
- 2026-11-15 (`3269e40`): `llm` service and `ollama-models` volume, NVIDIA overlay for all
  services, `scripts/run.sh` and `scripts/check_host.sh` replace `scripts/run_on_fedora.sh`.
- 2026-11-16 (`bb5dd1a`, `926c94b`, `dde7834`): `llm` logs pull results, polls health every
  10 s only until healthy (then every 5 min), preloads the model.
- 2026-11-16 (`d7eae12`, `b38d1bd`): `sim` overlay changed for EGL rendering (ADR-0007).
- 2026-11-22 (`e5d4cd8`): `LLM_CONTEXT` passed to `agent`.
- 2026-11-23 (`8f40761`): `experiments/` mounts, package mount in `sim`, default model
  `qwen3-vl:8b`.
- 2026-11-30 (`c941abc`): `PX4_GZ_WORLD` passed to `agent`.
