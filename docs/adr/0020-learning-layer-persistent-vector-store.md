# ADR-0020: The learning layer is a persistent JSONL vector store on a Docker volume, with all-MiniLM-L6-v2 embeddings, a deterministic hashing fallback, seeded SOPs and `rag_query`/`rag_insert` services

- **Status:** Accepted (partially implemented), amended 2026-11-15 (`query_memory` waits only 1 s for the learning service). The store, seeding, both services and the reasoning tool `query_memory` exist (2026-11-03). Writing an after-mission report back to the store is planned but not built, and nothing calls `rag_insert`.
- **Date:** 2026-11-03
- **Related:** ADR-0002 (ground rule; the v0 store was rewritten in the rebuild), ADR-0003 (learning is one of the five layers), ADR-0005 (the `agent-data` volume and the agent image), ADR-0006 (CUDA torch on the GPU VM), ADR-0017 (`query_memory` is one tool in the `ToolRegistry`), ADR-0018 (in-mission memory, which is separate from this cross-mission store), ADR-0019 (a seeded SOP refers to the MCP dispatch tool), ADR-0021 (the store is plain Python and unit-tested)
- **Evidence:** `8786d3f` (v0 store), `e345770`, `72bca1f`, `3269e40`; `src/agentic_uav/agentic_uav/learning/vector_store.py`, `src/agentic_uav/agentic_uav/learning/learning_node.py`, `src/agentic_uav/agentic_uav/learning/sop_documents.py`, `src/agentic_uav_interfaces/srv/RAGQuery.srv`, `src/agentic_uav_interfaces/srv/RAGInsert.srv`, `src/agentic_uav/agentic_uav/reasoning/reasoning_node.py` (`query_memory`, `_tool_memory`), `src/agentic_uav_bringup/config/params.yaml` (`learning_node`), `compose.yaml` (`agent-data:/data`), `docker/agent-requirements.txt`, `docker/agent.Dockerfile`, `src/agentic_uav/test/test_vector_store.py`, `docs/REBUILD_PLAN.md` (Phase 5)

## Context

Terms: RAG (retrieval-augmented generation) means looking up stored text and giving it
to an LLM (large language model) as context. An embedding is a vector that represents
a text, so that similar texts have similar vectors. A vector store holds documents with
their embeddings and returns the closest ones to a query. JSONL means one JSON object
per line. SOP means standard operating procedure. ROS is the Robot Operating System.

The five-layer design has a learning layer: procedures and past mission reports that
the agent can search, kept across missions. v0 had `SemanticVectorStore`. It lived only
in memory (nothing survived a restart). It used 128-dimension vectors. Its fallback
embedder used Python's built-in `hash()`. The rebuild's `vector_store.py` docstring
calls its own hashing "stable across processes, unlike hash()". The REBUILD_PLAN Phase 5 sets the rules:
persist to `/data` on a volume, and "the fallback embedder must be deterministic (no
Python `hash()`)".

## Decision

- **Storage.** `VectorStore` keeps documents as JSONL at `store_path: /data/memory.jsonl`.
  `/data` is the named Docker volume `agent-data` (`compose.yaml`), so it survives
  container restarts and `docker compose down`. Each insert appends one line.
  Embeddings are not stored: they are recomputed from `title + content` when the file
  is loaded.
- **Embeddings.** With `embedder: sentence-transformers` (the default),
  `SentenceTransformerEmbedder` loads `all-MiniLM-L6-v2` with normalised output. If
  loading raises an exception, `HashingEmbedder` is used instead and the node logs a
  warning. Any other `embedder` value selects `HashingEmbedder` without a warning. `HashingEmbedder` is a 256-dimension
  hashed bag of words plus character trigrams (word weight 1.0, trigram weight 0.5,
  L2-normalised). Each token is bucketed with `hashlib.blake2b` (4-byte digest), so the
  same text gives the same vector in every process.
- **Query.** The score is the dot product of normalised vectors (cosine similarity).
  The result is filtered by exact `category` if one is given and sorted. It returns
  `top_k` results (at least 1). The service uses 3 when `top_k` is 0.
- **Seeding.** If the store is empty at start, `learning_node` inserts the 5 documents
  in `sop_documents.py`: `SOP-SAR-001` (survivor confirmation), `SOP-HAZ-002` (fire
  standoff), `SOP-LZ-003` (landing zone clearance), `REG-FAA-004` (geofence 25 m /
  150 m, return to launch below 20 % battery) and `MEM-MISSION-2025-09` (a "Mission
  Bravo" after-action review). These are the v0 `default_sop_knowledge.py`, renamed
  unchanged.
- **Interfaces.** ROS services `/learning/rag_query` (`RAGQuery`: `query_text`,
  `top_k`, `filter_category` → `document_ids`, `contents`, `similarity_scores`) and
  `/learning/rag_insert` (`RAGInsert`: `document_id`, `content`, `category` (default
  `GENERAL`), `metadata_json`).
- **Use by reasoning.** `reasoning_node` registers the tool `query_memory` ("Search
  procedures and past mission reports."). It calls `rag_query` with `top_k=3` and
  waits only 1 s for the service, because "the learning layer is optional (off on
  small VMs)". If the service is missing, the tool returns an error to the LLM.
- **Planned, not built:** after each mission, the agent writes an after-action summary
  into the store (REBUILD_PLAN Phase 5).

## Alternatives considered

- **v0 in-memory `SemanticVectorStore` with a `hash()`-based fallback.** Replaced in
  `e345770`. Nothing persisted, and `hash()` vectors were not stable across processes
  (see Context).
- **v0 detail differences.** v0 matched categories case-insensitively, and its
  `rag_insert` handler used the default category `MISSION_LOG`. The rebuild matches
  exactly and the service defaults to `GENERAL`. The
  record does not state the reason.
- Not evaluated: a vector database (any dedicated store) or saving the embeddings
  themselves. The record shows neither being considered.

## Consequences

### Positive

- Documents survive restarts. Switching embedders cannot leave stale vectors, because
  vectors are rebuilt on load.
- The layer still works without `sentence-transformers` or its model weights, and the
  hashing results are the same every run. The record has no comparison of retrieval
  quality between the two embedders.
- The core store has no ROS dependency, so it is tested with plain pytest.

### Negative and risks

- The seeded texts were written for v0 and do not match this vehicle or world. The
  repository has no record of checking them. `SOP-SAR-001` mentions a camera gimbal
  and an "MCP Emergency Dispatch service". The camera here is fixed at 45° and no MCP
  tool is connected (ADR-0019). `MEM-MISSION-2025-09` is phrased as a real past mission
  ("Sector Bravo", a landing zone at [18.2, -4.5, 0.0]), but no such mission exists in
  this repository's records. An LLM that queries memory may act on them.
- Re-inserting an existing ID replaces it in memory but appends a second line to the
  file. The file only grows.
- Neither the file nor the query result records which embedder is in use. Scores from
  the two embedders are on different scales and should not be compared (inferred).
- Inferred: `SentenceTransformer("all-MiniLM-L6-v2")` fetches weights when no local
  copy exists. Without network access on first start, the store falls back to hashing,
  and the only sign is one warning line in the log.
- Cross-mission learning does not happen yet. Missions only read; nothing writes a
  report back.

### Follow-ups

- Phase 5 (REBUILD_PLAN): write an after-action summary after each mission. **Accept:**
  restarting containers keeps inserted documents, and a second mission retrieves the
  first mission's report.
- Review or replace the seeded v0 documents (see risks above; not listed as a TODO in
  the record).

## Verification

- `src/agentic_uav/test/test_vector_store.py::test_persists_and_retrieves`: two
  documents are written, the file is reloaded into a new store, both are present, and
  the debris query returns the matching document first (hashing embedder).
- `src/agentic_uav/test/test_vector_store.py::test_hashing_embedder_is_deterministic`.
  It compares two encodings in one process, so it does not test stability across
  processes directly. That property comes from using `blake2b` instead of `hash()`.
- Not yet verified: the Phase 5 acceptance check (restart keeps documents in the
  Docker volume; a second mission retrieves the first one's report). The record also
  has no mission trace that called `query_memory`, and no measurement with
  `all-MiniLM-L6-v2` on the VM.

## History

- 2026-11-01 (`8786d3f`): v0 in-memory `SemanticVectorStore` with a `hash()` fallback
  and the same five seed documents.
- 2026-11-03 (`e345770`): persistent JSONL `VectorStore`, `blake2b` hashing fallback,
  seeding only into an empty store, and the reasoning tool `query_memory`. At this
  point it waited the full `service_timeout_s` for the service.
- 2026-11-15 (`72bca1f`): `query_memory` waits only 1 s for `rag_query`, because the
  learning layer may be switched off on small VMs.
- 2026-11-15 (`3269e40`): the agent image switches from CPU-only to CUDA 12.8 torch.
  The REBUILD_PLAN says this lets `sentence-transformers` run on the GPU.
