# ADR-0028: Keep raw captures and per-sample results git-ignored on the VM; commit only `scenes.json`, hand-copied figures and transcribed numbers

- **Status:** Accepted, amended 2026-11-24 (demo output ignored; figures export to `docs/figures/paper/`) and 2026-11-30 (ignore patterns widened to `captures*/` and `results*/`). Gaps: the committed scorer output predates the 2026-11-30 results, and no archive or trace from published numbers to result files exists.
- **Date:** 2026-11-23
- **Related:** ADR-0006 (the remote VM where data is produced; the git-pull workflow), ADR-0005 (Compose bind-mounts `./experiments`), ADR-0022 (`scenes.json`, the committed ground truth), ADR-0023 (capture layout, JSONL results, demo isolation), ADR-0024 (one result file per model), ADR-0025 (the scorer that writes `summary.md`), ADR-0026 (Hajj captures and the generated person model, also ignored), ADR-0027 (the goal these results serve)
- **Evidence:** commits `8f40761`, `5af8747`, `9dba7c5`, `c51346d`, `603b153`, `48938b3`, `c941abc`, `25cc155`; files `.gitignore`, `compose.yaml`, `scripts/paper_figures.sh`, `scripts/rerun_models.sh`, `scripts/capture_scenes.sh`, `scripts/demo_scene.sh`, `src/agentic_uav/agentic_uav/experiment/analyse.py`, `src/agentic_uav/agentic_uav/experiment/score.py`, `docs/figures/paper/summary.md`, `docs/figures/paper/examples.md`, `docs/PAPER_RESULTS.md`, `docs/PAPER_REPRODUCTION.md`, `docs/RUN_GUIDE.md`, `docs/REBUILD_PLAN.md`

## Context

The paper reproduction runs on the remote Ubuntu VM (virtual machine) with the GPU
(graphics processing unit) (ADR-0006). The workflow is "edit on the Mac, push to GitHub, `git pull` on the VM, run
and test there, bring findings back" (`docs/REBUILD_PLAN.md`). `docs/RUN_GUIDE.md` says
to "copy findings or mission traces back to the Mac (commit them under `docs/` or paste
them into the chat)".

`compose.yaml` bind-mounts `./experiments` into the `sim` and `agent` containers at
`/experiments`, so every output lands in the VM's checkout of the repository:

- per scene, `experiments/paper/captures/scene_NN/`: 3 RGB (colour) frames (`rgb_K.png`),
  3 depth arrays (`depth_K.npz`), `meta.json` (poses, intrinsics, offsets) and
  `eval_true_pose.txt` (Gazebo's drone pose, for scoring only) (ADR-0023);
- `experiments/paper/results/<system>.jsonl` (JSONL, JSON Lines: one JSON object per
  line): one line per scene with timings, detections, the raw model reply, thinking
  text and token counts;
- `results/summary.md` and `results/summary.json` from the scorer (ADR-0025).

These outputs are what the published numbers are computed from. Whether they are in
the repository decides whether a reader can check or redo the analysis.

## Decision

1. **Raw data stays out of git.** `.gitignore` says: "Experiment captures and results
   (large; the scene set itself is committed)." Patterns:
   - `experiments/*/captures/` and `experiments/*/results/` (`8f40761`, 2026-11-23);
   - `experiments/paper/demo/` (`9dba7c5`, 2026-11-24), the live demo's output;
   - widened to `experiments/*/captures*/` and `experiments/*/results*/` (`c941abc`,
     2026-11-30), so `captures_hajj/` is ignored too.
   The generated `ihram_person` model is also ignored (ADR-0026).
2. **The scene set is committed.** `experiments/paper/scenes.json` (seed 0, 44 scenes)
   is the only tracked file under `experiments/` (`git ls-files experiments`).
3. **Results reach the repository in two ways.**
   - `scripts/paper_figures.sh`, run on the VM after scoring, copies `rgb_0.png` of chosen
     scenes (default 1 and 2) as `docs/figures/paper/scene_NN.png`, copies
     `results/summary.md`, and writes `examples.md` (each scene's ground truth and every
     system's output from `results/*.jsonl`). Its header says: "Then commit
     docs/figures/paper/ to share it". It reads only `captures/` and `results/`.
   - Numbers are typed by hand into `docs/PAPER_REPRODUCTION.md` ("First results") and
     `docs/PAPER_RESULTS.md`.
4. **Not committed:** the JSONL results, `summary.json`, `meta.json`,
   `eval_true_pose.txt`, depth arrays, and all frames except the exported examples.

The record states why raw data is ignored ("large"). It does not state where the raw
data is kept long-term, whether it is backed up, or how a published number traces back
to a result file. No rule covers these.

## Alternatives considered

- **Commit captures and results.** Not done: `8f40761` git-ignores them, with the
  comment that they are "large".
- **Share a small export instead.** Chosen in `9dba7c5`: two frames, the scorer summary
  and the examples page under `docs/figures/paper/`.
- Not evaluated: Git LFS (large file storage), a data-versioning tool, an external
  archive, or committing only the text results (JSONL and `summary.json`) without the
  images. The record shows none of them being considered.

## Consequences

### Positive

- The repository stays small: two example frames (53 KB and 37 KB).
- Scenes regenerate from seed 0, and `scenes.json` fixes them. On the VM, new models can
  be run on the kept captures without flying again (A1 on 2026-11-30, ADR-0024).
- Demo runs and Hajj captures cannot overwrite the recorded data (separate, ignored
  directories).

### Negative and risks

- **The 2026-11-30 table has no committed source.** `25cc155` changes only
  `docs/PAPER_RESULTS.md`. The VM step said to "send back
  `experiments/paper/results/summary.md`", but `docs/figures/paper/summary.md` was not
  updated: it still shows 3 systems (`rule`, `agentic_qwen3-vl-8b`,
  `agentic_qwen3-vl-8b_run2`), last changed on 2026-11-24 (`603b153`).
  `docs/PAPER_RESULTS.md` links it as "Full scorer output with all tests", but the
  five-system scoring behind the "Faster models" table and the Tukey remark (all five
  systems) is not in the repository. Neither is the instruct-vs-thinking Mann-Whitney
  result.
- **A renamed system.** `analyse.py` names a `--no-think` run `agentic_<model>_nothink`;
  no code writes `_run2`. Commit `603b153` ("figures with run 2 relabelled") shows the
  same run as `_run2`. The scorer names each system after its file name (`score.py`).
  The record does not say how the name changed. Likely reason (inferred): the JSONL file
  was renamed on the VM and rescored. A rerun of the code would produce `_nothink` again.
- **Committed figures can lag the code.** On 2026-11-24, `c51346d` (00:26) committed a
  summary whose format matches the scorer before `5af8747` (00:02 the same night):
  situation accuracy "n/a" for run 2 and no "samples without an assessment" row.
  `5af8747` had changed exactly these. `603b153` replaced the summary about five minutes
  later (00:31).
- **Some published numbers have no script behind them**: hover accuracy
  (0.002-0.31 m, heading within 0.33 deg; `score.py` reads neither `meta.json` nor
  `eval_true_pose.txt`, ADR-0023) and the 6-159 s range per sample (the summary has
  mean, SD (standard deviation) and median only).
- **One copy.** The raw data exists only in the VM's checkout. The record mentions no
  backup.
- **Little provenance per record.** Each JSONL line stores the model tag, temperature,
  think flag and YOLO weights name, and the frame path relative to the captures
  directory (`scene_NN/rgb_0.png`). It does not store the git commit, the date, the
  Ollama model digest, or which captures directory (grey or Hajj). `OLLAMA_TAG`
  defaults to `latest`.
- **Hajj results have no documented place.** `results*/` allows a separate directory,
  but no doc names one, and `paper_figures.sh` reads only `captures/` and `results/`.
  Inferred from the code: analysing `captures_hajj` with the default `--results` would
  find every scene already in, for example, `rule.jsonl` and analyse none.

### Follow-ups

- Run `scripts/paper_figures.sh` on the VM and commit the five-system `summary.md`, so
  the linked "full scorer output" matches `docs/PAPER_RESULTS.md`.
- Choose a results directory for the Hajj captures (ADR-0026) and let
  `paper_figures.sh` take the captures and results directories as arguments.
- Not in the record (open questions): where raw data is archived, and whether result
  records should carry the commit and model digest.
- `.env.example`: "Pin the Ollama image once a version works"; not done.

## Verification

- `git ls-files experiments` lists only `experiments/paper/scenes.json`.
- Run 1 numbers in `docs/PAPER_RESULTS.md` match `docs/figures/paper/summary.md`:
  processing time, mean (SD), 0.018 (0.006) s and 21.638 (10.102) s; confidence
  0.899 and 0.940; person-count error 0.36 and 0.20.
- The "Faster models" numbers (2026-11-30): not verifiable from the repository.
- `scripts/paper_figures.sh` has no test. The result-file naming (`_nothink`) and the
  skip-done-scenes logic behind the "renamed system" and "Hajj results" risks above are
  covered by `test_capture_frames_and_resume` in `src/agentic_uav/test/test_analyse.py`.

## History

- 2026-11-23 (`8f40761`): captures and results ignored; `scenes.json` committed.
- 2026-11-24 (`9dba7c5`): demo output ignored; `scripts/paper_figures.sh` added.
- 2026-11-24 (`c51346d`, `603b153`): example figures committed, then replaced with a
  newer summary and the `_nothink` run relabelled `_run2`.
- 2026-11-30 (`c941abc`): patterns widened to `captures*/` and `results*/`.
- 2026-11-30 (`25cc155`): new results typed into `docs/PAPER_RESULTS.md` only.
