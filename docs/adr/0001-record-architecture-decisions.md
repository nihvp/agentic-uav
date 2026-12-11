# ADR-0001: Record architecture decisions as ADRs in `docs/adr/`

- **Status:** Accepted
- **Date:** 2026-12-11
- **Related:** ADR-0002 (the rebuild, the first decision in the record), ADR-0003 (the layer architecture most ADRs refer to), ADR-0022 (the paper reproduction, the current focus of the record)
- **Evidence:** `925ecc4` (branch `paper-sim` head when these ADRs were written; it also git-ignores `docs/explainer/`); `docs/REBUILD_PLAN.md`, `docs/PAPER_REPRODUCTION.md`, `docs/PAPER_RESULTS.md`, `docs/RUN_GUIDE.md`, `README.md`, `compose.yaml`, `src/agentic_uav_bringup/config/params.yaml`

## Context

An ADR (Architecture Decision Record) is a short document that records one design
decision: what was decided, why, what else was considered, and what follows from it.

Until 2026-12-11 this project had no ADRs. Its decisions were spread over several
places:

- `docs/REBUILD_PLAN.md` mixes the plan (phases and acceptance checks), dated status
  logs (for example "Status (2026-11-16), measured on the VM") and some reasons (for
  example the paragraph "Why Ollama, not vLLM").
- `docs/PAPER_REPRODUCTION.md` mixes the reproduction plan, the differences from the
  paper, run steps and results.
- Comments in `compose.yaml` and `params.yaml` carry reasons for single values (for
  example why `PX4_PARAM_EKF2_MAG_TYPE` is 1, or why `llm.reasoning_effort` is empty).
- Commit messages carry the rest. The repository has 41 commits on four branches
  (`main`, `rebuild`, `paper-sim`, `archive/v0`).

A reader new to the project, or to robotics, has to read all of these and the git
history to learn why the stack looks the way it does. Status sections in the plan
are also rewritten as work goes on (for example `c81d557`, "plan: rewrite the run 3
diagnosis"), so an earlier reason can disappear from the current text and survive
only in history.

## Decision

The project records each significant architecture decision as one Markdown file in
`docs/adr/`.

**File name.** `NNNN-short-kebab-slug.md`, where `NNNN` is a four-digit number and the
slug is a few lowercase words joined by hyphens.

**Numbering.** Numbers are identifiers, not a timeline. They were assigned when the
whole set was planned and are grouped by topic, so they do not follow date order
(for example ADR-0006 is dated 2026-11-15, while the later-numbered ADR-0009 and
ADR-0021 are dated 2026-11-03). A number is
never reused, even if its ADR is superseded. A new decision takes the next unused
number after the highest one in the directory (ADR-0032 for the next one, since the
set ends at ADR-0031).

**Structure.** Every ADR has, in this order:

1. A title `# ADR-NNNN: <title that states the decision>`.
2. A header list: **Status**, **Date**, **Related** (other ADRs and why), **Evidence**
   (7-character commit hashes and repository paths).
3. `## Context`: the problem or force that made a decision necessary.
4. `## Decision`: what was decided, in the active voice, with concrete values.
5. `## Alternatives considered`: only alternatives that appear in the repository
   (docs, code comments, commit messages, earlier code, branch `archive/v0`). An
   obvious option that the record does not show being evaluated goes in a last bullet
   that starts with "Not evaluated:".
6. `## Consequences` with `### Positive`, `### Negative and risks`, `### Follow-ups`.
7. `## Verification`: measured numbers, unit tests (by file), checks, or "Not yet
   verified".
8. `## History`: dated bullets, only when the decision changed over time.

**Statuses.**

- `Proposed (not yet implemented)`: written down, not yet in the code.
- `Accepted`: implemented and in force.
- `Accepted (partially implemented)` or `Proposed (partially implemented)`: part of the
  decision is in the code and the rest is planned. The Status line says which part is
  which (used, for example, by ADR-0019 and ADR-0020).
- `Accepted, amended YYYY-MM-DD (what changed)`: still in force, but a later commit
  changed part of it. The change is also listed under History.
- `Superseded by ADR-XXXX`: replaced by a later decision.

**Dates.** The Date is the author date (`git log --date=short`) of the commit that
first introduced the decision. If the docs record a date for the decision itself (for
example "after the 2026-11-30 supervisor meeting" in `docs/PAPER_REPRODUCTION.md`),
that date is used. Amendments carry their own dates.

**How to supersede.** Write a new ADR with the next number. In the new ADR, say which
ADR it replaces under Related and Context. In the old ADR, change only the Status line
to `Superseded by ADR-XXXX` and add a dated History bullet. The old body is not
rewritten or deleted, so the earlier reasoning stays readable.

**Accuracy rules.** Every number, date, commit, file and reason must be traceable to a
file or commit. Where the record does not give a reason, the ADR says "The record does
not state the reason". A guess is allowed only as a sentence labelled "Likely reason
(inferred):" and only when the code strongly supports it. People are named only as "the
project owner" and "the supervisor". `docs/explainer/` is a personal study page
(git-ignored in `925ecc4`) and is not a source.

**Retrospective set.** The first 31 ADRs (ADR-0001 to ADR-0031) were written on
2026-12-11, retrospectively. ADR-0001 to ADR-0026 were planned up front; ADR-0027 to
ADR-0031 were added the same day after a completeness review of the set found
decisions it had missed. All were written from the repository history: the four branches, the docs
listed under Evidence, the code and tests under `src/`, and the commit messages and
diffs. They describe decisions that were already made; they do not make new ones.

## Alternatives considered

- **Keep decisions only in `docs/REBUILD_PLAN.md` and `docs/PAPER_REPRODUCTION.md`.**
  This was the practice up to 2026-12-11. ADRs were added because those files are plans
  and status logs: reasons sit next to measurements and to-do lists, and status bullets
  are rewritten as work moves on (see Context). The two documents stay as they are;
  ADRs point into them.
- **Rely on commit messages.** The commit messages are detailed (for example `c81d557`
  explains the heading fix), but a reader has to know which commit to open, and a
  decision often spans several commits and branches.
- Not evaluated: other ways to keep decision records (a wiki, issue tracker, or ADR
  tooling). The record does not show any of them being considered.

## Consequences

### Positive

- One place lists the decisions, each with its reason, its evidence and its status.
- Each ADR names the commits and files that implement it, so a claim can be checked.
- Implemented, planned and not-started work are told apart in the Status line and in
  the Follow-ups.

### Negative and risks

- A retrospective ADR can only report what the record contains. Several reasons were
  never written down; those ADRs say so instead of filling the gap.
- ADRs repeat some content from `docs/REBUILD_PLAN.md` and
  `docs/PAPER_REPRODUCTION.md`. If one changes and the other does not, they drift.
- Numbers grouped by topic do not show the order in which decisions were made; the
  Date line does.

### Follow-ups

- The index is `docs/adr/README.md`, linked from `README.md`. Keep it in step when an
  ADR is added or its status changes.
- Write an ADR when a new decision is made, in the same change as the code, starting at
  ADR-0032.
- Update the Status of affected ADRs when open work lands (for example Phase 4 MCP,
  ADR-0019, or the response demo in `docs/PAPER_REPRODUCTION.md`).

## Verification

- The `docs/adr/` directory exists and holds the ADR files.
- Not yet verified: there is no automated check that every ADR follows the structure
  above or that its cited commits and paths exist. A reviewer checks this by hand.
