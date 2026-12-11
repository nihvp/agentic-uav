# ADR-0029: Branch model: `main` still holds the v0 prototype; the rebuild is stacked on `rebuild` and then `paper-sim`, and nothing has been merged

- **Status:** Accepted (current practice; never written down before this ADR, and the record does not say whether it is meant to last)
- **Date:** 2026-11-03
- **Related:** ADR-0001 (lists the four branches but not which one is authoritative), ADR-0002 (archives v0 and starts the rebuild on `rebuild`), ADR-0006 (the push and `git pull` workflow that moves code to the VM), ADR-0022 (the paper reproduction that lives on `paper-sim`), ADR-0030 (repeating an experiment also needs to know which commit produced it)
- **Evidence:** `8786d3f`, `c67057b`, `e345770`, `a0162ed`, `8f40761`, `96520f2`, `727144a`, `925ecc4`; `docs/REBUILD_PLAN.md` (opening paragraph, "Paper reproduction (branch `paper-sim`)"), `docs/PAPER_REPRODUCTION.md` ("Branch `paper-sim`"), `docs/PAPER_RESULTS.md` ("Branch `paper-sim`"), `docs/RUN_GUIDE.md` (header and "Clone the repo"), `README.md`; output of `git branch -a -v`, `git log --graph --oneline --all`, `git ls-remote --symref origin HEAD`, and the local reflog (`git reflog --all`)

## Context

The project is kept in one git repository with a GitHub remote called `origin`. A git
branch is a named line of commits. The remote's default branch (`origin/HEAD`) is the
one a plain `git clone` checks out. Here `origin/HEAD` points to `main`
(`git ls-remote --symref origin HEAD` prints `ref: refs/heads/main`).

As of 2026-12-11 the repository has four branches:

| Branch | Head | Commits | What it holds |
|---|---|---|---|
| `main` | `96520f2` (2026-11-24) | 2 | The v0 prototype `8786d3f` (2026-11-01), plus `96520f2` "Stop tracking __pycache__" |
| `archive/v0` | `c67057b` (2026-11-03) | 2 | `8786d3f` plus `c67057b` "Archive v0 prototype before rebuild" |
| `rebuild` | `a0162ed` (2026-11-22) | 22 | `archive/v0` plus 20 rebuild commits, from `e345770` to `a0162ed` |
| `paper-sim` | `925ecc4` (2026-12-11) | 40 | `rebuild` plus 18 paper reproduction commits, from `8f40761` to `925ecc4` |

The history is a straight stack with one side branch:

```
8786d3f ── c67057b (archive/v0) ── e345770 … a0162ed (rebuild) ── 8f40761 … 925ecc4 (paper-sim)
   └── 96520f2 (main)
```

- `rebuild` starts from `archive/v0`: `c67057b` is an ancestor of `rebuild`.
- `paper-sim` is a straight continuation of `rebuild`. Their merge base is `a0162ed`,
  the head of `rebuild`, so `rebuild` has no commit that `paper-sim` lacks.
- `96520f2` branches off `8786d3f`. It is not in `archive/v0`, `rebuild` or
  `paper-sim`. It removes 30 committed `__pycache__` files and changes nothing else
  (`git diff --stat 8786d3f main`: 30 files, 0 insertions, 0 deletions).
  `c67057b` had already removed the same kind of files on the archive branch, together
  with adding a `.gitignore`. `main` has no `.gitignore`.

The local reflog (kept only on the Mac, not on the remote) shows the order of events:
`main` cloned on 2026-11-01; `archive/v0` created from `8786d3f` and `rebuild` created
from `c67057b` on 2026-11-03; `paper-sim` created from `a0162ed` on 2026-11-22 (its first
commit, `8f40761`, is dated 2026-11-23); on 2026-11-24 the project owner checked out
`main`, committed `96520f2`, pushed it, and returned to `paper-sim`.

What a reader finds on each branch:

- **`main` (the default).** The v0 README ("ROS 2 Humble + Gazebo Harmonic", "Google
  Gemini API") and the v0 code. This includes the offline fallback planner
  (`_generate_simulated_react` in `reasoning/gemini_client.py`, which on `main`
  returns canned answers by matching keywords in the prompt; `c67057b` later turned it
  into the regex planner that ADR-0002 describes) and the synthetic YOLO (You Only Look
  Once, an object detector) fallback ("Activating high-fidelity synthetic perception
  engine." in `perception/yolo_detector.py`). ADR-0002 rejected both. The relay and the
  `GazeboWorldMonitor` that ADR-0002 also describes are not on `main`; they were
  uncommitted v0 work that only `c67057b` captured.
- **`rebuild`.** The rebuild through Phase 3 run 2 and the heading fix. It has no
  paper reproduction code or docs.
- **`paper-sim`.** Everything current: the rebuild, `docs/PAPER_REPRODUCTION.md`,
  `docs/PAPER_RESULTS.md`, the `experiment` package, the `hajj_sar` world. The ADRs in
  `docs/adr/` were written in the `paper-sim` working tree on 2026-12-11 and are not yet
  committed. `origin/paper-sim` is at `727144a`; the local `925ecc4` is not yet pushed.

The docs name branches but never say which one is authoritative:

- `docs/REBUILD_PLAN.md` opens with "This branch (`rebuild`) starts from a clean
  skeleton." The sentence dates from `e345770` and is unchanged on `paper-sim`.
- `docs/REBUILD_PLAN.md`, `docs/PAPER_REPRODUCTION.md` and `docs/PAPER_RESULTS.md`
  each say the reproduction is on branch `paper-sim`.
- `docs/RUN_GUIDE.md` says the VM (virtual machine: the remote Ubuntu machine with the NVIDIA GPU,
  ADR-0006) copy is "a git clone, branch `rebuild`" and its
  setup step runs `git clone -b rebuild …` (both since `3269e40`, path changed in
  `c254e50`). A clone made that way has no paper reproduction. The record does not say
  how the VM checkout was moved to `paper-sim`.
- `README.md` on `paper-sim` says "Status: rebuild in progress" and does not mention
  `paper-sim`.

No commit message, doc or code comment explains why the rebuild was not put on
`main`, why `96520f2` was made on `main` instead of moving `main` forward, or when (or
whether) `rebuild` and `paper-sim` will be merged. The record does not state the
reason.

## Decision

This ADR records the branch model as it is practised. It does not change it.

1. `main` stays at the v0 prototype. The rebuild is not merged into it, and the
   remote's default branch stays `main`.
2. `archive/v0` (`c67057b`) is the reference copy of v0 (ADR-0002).
3. Rebuild work went onto `rebuild` (from `e345770`, 2026-11-03, to `a0162ed`,
   2026-11-22).
4. Paper reproduction work goes onto `paper-sim`, branched from the head of `rebuild`
   and continued in a straight line. `rebuild` has not been updated since
   (`a0162ed`). `paper-sim` is the branch with the current code and docs.
5. Nothing has been merged in any direction. There are no merge commits in the
   repository.

## Alternatives considered

- **Commit the rebuild directly on `main`.** Not done: `e345770` went onto the new
  `rebuild` branch. The record does not state the reason.
- **Continue the paper reproduction on `rebuild`.** Not done: `paper-sim` was created
  from `a0162ed` on 2026-11-22. The record does not state the reason.
- **Clean up `main` in place.** This is what `96520f2` did on 2026-11-24: it removed the
  committed `__pycache__` files from `main` and left the v0 code there. The commit
  message gives no reason beyond its title.
- Not evaluated: moving `main` forward to `rebuild` or `paper-sim` (a fast-forward for
  `rebuild`; `main` would first need `96520f2` dealt with), changing the remote's
  default branch to `paper-sim`, or marking results with git tags. The record does not
  show any of these being considered.

## Consequences

### Positive

- The v0 code stays easy to find on two branches, which ADR-0002 and several other ADRs
  rely on for comparisons.
- The rebuild history is linear. `rebuild` can be brought level with `paper-sim` by a
  fast-forward, because `rebuild` has no commits of its own.
- The paper reproduction commits are easy to list: `git log rebuild..paper-sim` (18
  commits, all but `d13d753` and `925ecc4` prefixed `paper-sim:`).

### Negative and risks

- Anyone who clones the default branch gets the v0 code and README, which ADR-0002
  rejected as faking outcomes. Nothing on `main` points to the other branches.
- The run guide's clone command (`git clone -b rebuild`) gives a VM checkout without the
  paper reproduction, while `docs/PAPER_REPRODUCTION.md` assumes the VM can `git pull`
  paper-sim changes.
- Docs on `paper-sim` still call the branch `rebuild` (`docs/REBUILD_PLAN.md` opening,
  `docs/RUN_GUIDE.md` header). A reader cannot tell from the docs which branch is
  current.
- `main` and the other branches have diverged (`96520f2` is only on `main`), so a later
  merge into `main` is no longer a plain fast-forward.
- `main` has no `.gitignore`, so `__pycache__` files can be committed there again.
- Results in `docs/PAPER_RESULTS.md` do not name the commit or branch that produced
  them, beyond "Branch `paper-sim`" (see ADR-0030).
- At the time of writing, `925ecc4` and the ADRs exist only on the Mac.

### Follow-ups

The docs list no follow-up for branches. Open questions this ADR raises (not in the
record):

- Decide which branch is authoritative and say so in `README.md`. Either move `main`
  forward (or change the remote's default branch), or add a note on `main` that points
  to the current branch.
- Decide whether `rebuild` is still used, or should be fast-forwarded to `paper-sim`.
- Update `docs/RUN_GUIDE.md` (clone command and header) and the opening sentence of
  `docs/REBUILD_PLAN.md` to name the current branch.
- Commit the ADRs and push `paper-sim`.

## Verification

Checked on 2026-12-11 with read-only git commands:

- `git log --oneline main` lists only `96520f2` and `8786d3f`.
- `git branch -a -v`: `rebuild` `a0162ed`, `paper-sim` `925ecc4` (ahead of
  `origin/paper-sim` `727144a` by 1), `archive/v0` `c67057b`,
  `remotes/origin/HEAD -> origin/main`.
- `git merge-base rebuild paper-sim` is `a0162ed` (the head of `rebuild`).
- `git rev-list --count` gives 40 for `paper-sim`, 22 for `rebuild`, 2 for `main` and 2
  for `archive/v0`; `rebuild..paper-sim` is 18.
- `git log --graph --oneline --all` shows `96520f2` branching off `8786d3f` and no merge
  commits.
- Not yet verified: there is no check that stops work from landing on the wrong branch.

## History

- 2026-11-01: v0 committed on `main` (`8786d3f`).
- 2026-11-03: `archive/v0` created and `c67057b` committed; `rebuild` created from it,
  first rebuild commit `e345770`.
- 2026-11-15: the run guide tells the VM to clone `-b rebuild` (`3269e40`).
- 2026-11-22: last commit on `rebuild` (`a0162ed`); `paper-sim` created from it.
- 2026-11-23: first `paper-sim` commit (`8f40761`).
- 2026-11-24: `96520f2` committed and pushed on `main` only.
- 2026-12-11: `paper-sim` at `925ecc4`; still nothing merged.
