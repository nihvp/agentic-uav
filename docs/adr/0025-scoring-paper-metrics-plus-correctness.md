# ADR-0025: Score with the paper's metrics and tests, and add correctness against the ground truth

- **Status:** Accepted, amended 2026-11-23 (LLM diagnostics) and 2026-11-24 (unparseable or unassessed replies count as misses)
- **Date:** 2026-11-23
- **Related:** ADR-0022 (the ground truth in `scenes.json`), ADR-0023 (the JSONL results being scored), ADR-0024 (the models compared), ADR-0021 (scoring logic tested with plain pytest), ADR-0026 (the Hajj-world captures still to be scored)
- **Evidence:** commits `98baa52`, `9aa0eb1`, `5af8747`, `25cc155`; files `src/agentic_uav/agentic_uav/experiment/score.py`, `src/agentic_uav/test/test_score.py`, `docs/PAPER_REPRODUCTION.md`, `docs/PAPER_RESULTS.md`, `docs/figures/paper/summary.md`

## Context

The reproduction must report results "with the same metrics" as the paper
(`docs/PAPER_REPRODUCTION.md`). The paper reports, per system:

- processing time per sample;
- detection confidence (the score of YOLO, the object detector, or the self-reported
  score of the LLM, large language model);
- persons detected (of 44);
- ARR, Action Recommendation Rate: share of samples with non-empty recommended actions;
- CAR, Contextual Analysis Rate: share of samples whose `surrounding_features` is longer
  than 50 characters.

Its statistics: Shapiro-Wilk (normality), Levene (equal variances), one-way ANOVA (analysis of
variance) with Tukey HSD (honestly significant difference), Mann-Whitney U where normality fails, Cohen's d and rank-biserial effect
sizes, chi-square for rates, alpha = 0.05.

These metrics do not say whether a system was **right**. ARR counts any action,
including "continue monitoring" in a normal scene, and LLM confidence is self-reported
(`docs/PAPER_REPRODUCTION.md`, "Caveats in the paper"). Because this project generates
its own scenes (ADR-0022), it has a ground truth and can measure correctness.

## Decision

`experiment/score.py` (agent container; scipy comes with ultralytics) joins every
`results/*.jsonl` with `scenes.json` and writes `results/summary.md` and
`results/summary.json`. It is the only step besides the spawner that reads the ground
truth (scene labels and people) to produce results. The figure script
`scripts/paper_figures.sh`, run after scoring, also reads the labels and people to
print them next to the example frames (ADR-0002, ADR-0022). The capture step also opens
`scenes.json`, but only for the viewpoint and heading (ADR-0023). (The module docstring
says the scorer is the only step besides spawning that reads `scenes.json`; that
wording overlooks capture and the figure script.)

**Paper metrics, per system:** mean, SD (standard deviation) and median processing time; mean confidence
(rule: YOLO's top score, 0.0 when nothing is found; agentic: the self-reported value,
"85" read as 0.85); persons detected; ARR; CAR (`CAR_MIN_CHARS = 50`).

**Paper tests:**

- Continuous metrics (time, confidence): Shapiro-Wilk per system and Levene. With 3 or
  more systems, one-way ANOVA plus Tukey HSD; with 2, Welch's t-test. For every pair:
  Mann-Whitney U (two-sided), Cohen's d (pooled SD) and rank-biserial r, computed so both
  effect sizes have the same sign. If any system fails Shapiro-Wilk (p <= 0.05, or
  fewer than 3 distinct values), `test_used` is Mann-Whitney for every pair.
- Rates (persons detected, ARR, CAR, correct response): chi-square across all systems;
  per pair, Fisher's exact test when an expected count is below 5, else chi-square.
  Identical all-yes or all-no columns get p = 1.
- alpha = 0.05.

**Independent samples, kept for comparability.** Like the paper, the scorer treats
systems as independent samples, although all of them saw the same frames.

**Correctness, not in the paper:**

- situation accuracy, emergency recall, false-alarm rate in normal scenes;
- correct response: in an emergency, `LAND_AND_DEPLOY_RESCUE_KIT` or
  `ALERT_EMERGENCY_SERVICES` recommended; in a normal scene, neither. The rule baseline
  recommends nothing, so it scores 50 % by construction;
- person count error (mean absolute error and bias) against the true number of people,
  and YOLO's count error;
- unparseable replies.

**Unparseable replies count as misses** (since 2026-11-24). If a system assesses
situations at all, every sample is scored. A sample with no assessment (for example an
unparseable reply) is wrong: not a caught emergency and not a correct "normal". The
number of such samples is reported.

**Data handling:** the last record per scene wins (so `--only` re-analyses replace old
records); if systems cover different scenes, only the common scenes are scored, with a
warning. LLM diagnostics (LLM time, completion tokens, thinking length) are reported
too (added in `9aa0eb1`).

## Alternatives considered

- **Leave accuracy as "n/a" when any reply fails to parse** (first version,
  `98baa52`, required every sample to be assessed). Replaced in `5af8747` because one
  unparseable reply in run 2 made the whole column's accuracy n/a.
- **Paired tests** (the systems saw the same frames). Not used; `docs/PAPER_RESULTS.md`
  notes "paired tests would be stricter" and keeps the paper's independent-samples
  treatment. Not evaluated: specific paired tests (for example Wilcoxon signed-rank or
  McNemar); the record names no specific paired test.
- **Paper metrics only.** The record does not present this as an option that was
  weighed. Its reason for adding correctness is that ARR "measures willingness to
  recommend, not correctness" (`docs/PAPER_RESULTS.md`, "Limitations").

## Consequences

### Positive

- Results line up with the paper's Table 2 metric for metric.
- Correctness shows what the paper cannot: the agentic `qwen3-vl:8b` caught 22/22
  emergencies with 0/22 false alarms; `gemma3:4b` missed 2 of 22.
- A failed reply now lowers a system's score instead of hiding it.

### Negative and risks

- Independent-samples tests on paired data are less strict than paired tests
  (limitation stated in `docs/PAPER_RESULTS.md`).
- Tukey HSD pools the variance of all systems. With five systems, the thinking runs (SD
  up to 23 s) inflate it, so Tukey calls 1.5 s vs 0.018 s "not significant". Because the
  groups are not normal, the scorer's `test_used` is Mann-Whitney, which is significant
  for every agentic system vs YOLO.
- ARR and CAR are at ceiling (100 % for every agentic system) on these easy scenes, so
  they do not separate the models.
- Processing times are not like for like with the paper: the paper's YOLO time
  (29.5 us) is probably post-processing only; here YOLO takes 0.018 s including
  preprocessing.
- Confidence compares a detector score with a self-reported LLM number; neither is
  calibrated against correctness.

### Follow-ups

- Harder scenes so that correctness separates systems (`docs/PAPER_RESULTS.md`, "Next
  steps").
- Score the Hajj-world captures when they exist (ADR-0026).

## Verification

- `src/agentic_uav/test/test_score.py`: `test_sample_metrics_and_summary` (correct
  response, recall, false alarms, an unparseable sample counted as wrong, rule baseline
  has no accuracy), `test_end_to_end_report` (synthetic results for three systems,
  ANOVA present, ARR row), `test_effect_sizes_share_a_sign`.
- Run 1 (`docs/PAPER_RESULTS.md`): rule vs `qwen3-vl:8b`, all differences in time,
  confidence, ARR, CAR and correct response significant at p < 0.001; correct response
  22/44 (rule) vs 44/44 (agentic).
- Run 2 with one unparseable reply (scene 18) scored 43/44 situation accuracy, 21/22
  recall and 1 sample without assessment (`docs/figures/paper/summary.md`), showing the
  miss rule at work.

## History

- 2026-11-23 (`98baa52`): paper metrics and tests plus correctness; tested on synthetic
  results.
- 2026-11-23 (`9aa0eb1`): LLM time, completion tokens and thinking length.
- 2026-11-24 (`5af8747`): every sample of an assessing system is scored; missing
  assessments count as wrong.
- 2026-11-30 (`25cc155`): five systems scored together; Tukey's pooled-variance problem
  noted in `docs/PAPER_RESULTS.md`.
