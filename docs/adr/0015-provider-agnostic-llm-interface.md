# ADR-0015: Talk to every LLM through one `LLMProvider.complete` interface, with a local Ollama server behind an OpenAI-compatible adapter as the default

- **Status:** Accepted, amended 2026-11-15 (OpenAI-compatible adapter added and made the default, served by a local Ollama container; Gemini kept as an option) and 2026-11-22 (responses also carry `thinking` and `usage`)
- **Date:** 2026-11-03
- **Related:** ADR-0002 (ground rule: no faked outcomes, which ruled out the v0 offline fallback), ADR-0006 (move to the GPU VM that made a local model possible), ADR-0016 (which model runs behind this interface), ADR-0017 (the agent loop that calls `complete`), ADR-0018 (uses `usage` for the context budget), ADR-0021 (adapters are tested with plain pytest), ADR-0024 (local models only for the reproduction)
- **Evidence:** `e345770`, `72bca1f`, `3269e40`, `53fd452`, `e5d4cd8`; `src/agentic_uav/agentic_uav/reasoning/llm/base.py`, `llm/__init__.py`, `llm/openai_compat.py`, `llm/gemini.py`, `llm/scripted.py`, `reasoning/llm_check.py`, `reasoning/reasoning_node.py`, `src/agentic_uav_bringup/config/params.yaml`, `compose.yaml` (`llm` service), `.env.example`, `docs/REBUILD_PLAN.md` ("Move to the remote GPU VM", "Why Ollama, not vLLM")

## Context

The reasoning layer needs a large language model (LLM) that can call tools (it returns a
structured "call this function with these arguments" instead of free text).

The v0 prototype (branch `archive/v0`) had a `GeminiClient` tied to Google's SDK. When no
`GEMINI_API_KEY` was set, or the call failed, it switched to a "Deterministic ReAct
Simulation Mode": a rule-based planner that parsed the prompt with regular expressions
and produced fake answers. Tool calls were parsed out of free text
(`Thought: / Action: / Action Input:`), and a parse failure fell back to a default
`navigate_waypoint` to (5, 5, 4). Both behaviours return output that no model produced.
The rebuild's ground rule forbids that (`docs/REBUILD_PLAN.md`: "it never returns canned
success"), and the plan lists the regex "offline planner" as deleted outright.

The first rebuild used Gemini's free tier. `docs/REBUILD_PLAN.md` records why that did not
work: about 5 requests per minute and about 20 per day per model, so 1-2 missions a day
with 12 s pacing between steps — "Not enough to iterate on prompts." Model churn added
friction: the `params.yaml` comments in `72bca1f` say `gemini-2.5-*` was closed to new API
users, and `gemini-3.8-flash` took 80-90+ s per request on the free tier (2026-11-09).
Commit `72bca1f` states that Phase 3 acceptance "was not reached: the Gemini free tier
allows 1-2 missions a day."

The new remote virtual machine (VM) has a 16 GB NVIDIA GPU (graphics processing unit), so a model can run locally
with no quota (ADR-0006). Its video memory (VRAM) is shared with Gazebo rendering and
later YOLO (the person detector), and the stack sends one request at a time.

## Decision

1. **One interface.** `LLMProvider.complete(system, messages, tools) -> LLMResponse`
   (`llm/base.py`). Inputs are a system prompt, a list of `Message` (role `user`,
   `assistant` or `tool`), and `ToolSpec`s (name, description, JSON Schema parameters).
   The output is `text`, a list of `ToolCall`s, optional `provider_raw` (replayed
   verbatim, e.g. Gemini thought signatures), `thinking` (kept for the trace only) and
   `usage` (`prompt_tokens`, `completion_tokens` when the server reports them). Native
   tool calling is used; no tool call is ever parsed out of free text.
2. **Default adapter: `OpenAICompatProvider`** (`llm/openai_compat.py`, `openai` SDK).
   It speaks `/v1/chat/completions` with `tools`. `make_provider` maps the names
   `ollama`, `vllm` and `openai_compat` to it. The defaults are
   `llm.provider: ollama` and `llm.base_url: http://127.0.0.1:11434/v1`. Model text is
   cleaned of `<think>...</think>` blocks, Ollama's separate `reasoning` field goes to
   `thinking` (shortened to 400 characters), and malformed tool arguments are passed on
   as `{"invalid_json_arguments": raw}` so the tool registry rejects them visibly.
3. **Local server: Ollama** in the `llm` compose service (`ollama/ollama:${OLLAMA_TAG}`,
   host network, port 11434). The model name comes from `LLM_MODEL` in `.env`.
   `reasoning_node` uses the same variable, overriding `llm.model`, so "the model the llm
   service pulls and the one the agent asks for cannot drift apart".
4. **Gemini stays selectable** (`llm.provider: gemini`, `GeminiProvider` in
   `llm/gemini.py`). It has free-tier pacing (`llm.requests_per_minute`, default 0),
   429 retry using the server's `retryDelay`, a per-request timeout, and
   `llm.thinking_level`.
5. **`ScriptedProvider` is for tests only.** It replays a fixed list of responses, never
   looks at the world, and raises when it runs out. Its docstring says it "is not a
   fallback for a missing API key". There is no silent fallback anywhere: a missing
   Gemini key raises `GEMINI_API_KEY is not set`, and an unknown provider name raises
   `ValueError`.

## Alternatives considered

- **v0 `GeminiClient` with an offline rule-based fallback and text-parsed ReAct.**
  Rejected: it produced answers no model gave and defaulted to a waypoint on parse
  errors, which breaks the ground rule (ADR-0002).
- **Gemini free tier as the main provider** (the 2026-11-03 to 2026-11-15 setup).
  Replaced because of the quota limits quoted above. Kept as an option.
- **vLLM instead of Ollama.** Rejected for now. `docs/REBUILD_PLAN.md`: "vLLM reserves a
  fixed fraction of VRAM up front and is tuned for throughput across many requests; this
  stack sends one request at a time. Ollama loads 4-bit GGUF models, sizes its memory to
  the model and context, and has an OpenAI-compatible API." vLLM can be swapped in by
  pointing `llm.base_url` at it with `llm.provider: vllm`.
- **Not evaluated:** LM Studio and hosted OpenAI-compatible endpoints. The adapter
  docstring says they should work, but the record shows no run against them.

## Consequences

### Positive

- The move to the GPU VM changed only the adapter, container setup and docs. The plan
  says: "The layer code and ROS interfaces do not change for the move."
- Switching model or server is configuration only (`.env`, `params.yaml`).
- No API key, quota or internet access is needed for missions. Runs are free, so prompts
  can be iterated on (RUN_GUIDE: "There is no quota now").
- Adapters are unit-tested against fakes (`FakeClient`, a fake clock), with no server.

### Negative and risks

- **The interface is text-only.** `Message` has no image field. Both vision paths
  therefore call the `openai` SDK directly, outside `LLMProvider`: the `--vision` check
  in `llm_check.py` and `VisionLLM` in `experiment/analyse.py`. The provider
  abstraction does not cover them.
- **Provider-specific settings leak into `make_provider`** (`requests_per_minute`,
  `thinking_level` for Gemini; `reasoning_effort` for the OpenAI-compatible adapter).
  `reasoning_effort` is passed to the server unchanged, so what it does depends on the
  server and model (see ADR-0016).
- `GeminiProvider` does not fill `thinking`, so Gemini traces show no reasoning text.
- **Doc/code mismatch:** the `ScriptedProvider` docstring says to select it with
  `llm.provider: scripted`, but `make_provider` does not accept that name (it raises
  `ValueError`). Tests build it directly. In practice it cannot be selected at run time.
- `llm.provider: vllm` is accepted but has never been run.
- `OLLAMA_TAG` defaults to `latest`. The `.env.example` says to pin it "once a version
  works", which has not been done yet.

### Follow-ups

- Pin `OLLAMA_TAG` (`.env.example`).
- Either remove the `llm.provider: scripted` wording or add `scripted` to
  `make_provider`.
- If missions need images (for example the paper's live patrol, PAPER_REPRODUCTION
  section "Closer to the paper"), add image content to `Message` and to the adapters.

## Verification

- Unit tests: `src/agentic_uav/test/test_openai_compat.py` (tool-call parsing, request
  shape with system, tools and history, bad JSON arguments, `<think>` stripping,
  `reasoning` kept apart from text, `usage`). `src/agentic_uav/test/test_gemini_pacing.py`
  covers pacing and 429 handling; it is skipped when `google-genai` is not installed.
  `src/agentic_uav/test/test_agent_loop.py` drives the loop through `ScriptedProvider`.
  These tests were not re-run while writing this ADR.
- On the VM (`docs/REBUILD_PLAN.md`, 2026-11-16): `llm_check` PASS through this adapter
  with `qwen3:14b`, 1.9 s per warm request. Phase 3 runs 1-3 used `llm.provider: ollama`.
- `docs/PAPER_REPRODUCTION.md` status: `qwen3-vl:8b` passed `llm_check` (tools) and
  `llm_check --vision` on the VM.

## History

- 2026-11-03 (`e345770`): `LLMProvider` interface, `GeminiProvider` (native function
  calling; `params.yaml` set `llm.provider: gemini`, `llm.model: gemini-2.5-flash`),
  `ScriptedProvider` for tests.
- 2026-11-15 (`72bca1f`): Gemini pacing, 429 retries, timeout and thinking level, on the
  free tier at 5 requests per minute.
- 2026-11-15 (`3269e40`): `OpenAICompatProvider`, the `llm` Ollama service and `llm_check`.
  `llm.provider: ollama` becomes the default and Gemini pacing defaults to 0.
- 2026-11-16 (`53fd452`): Ollama's `reasoning` field kept for the trace.
- 2026-11-22 (`e5d4cd8`): `LLMResponse.thinking` and `usage` added; thinking leaves the
  replayed history.
