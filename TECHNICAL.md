# Technical explanation

## Pipeline

```
pin commit -> baseline suite -> analyze seams -> propose candidates -> build oracle -> gates -> select 5 -> package -> nop/oracle
```

1. **Pin.** `resolve_commit` expands the revision to a full 40-character SHA (stored in `task.toml [metadata] base_commit`,
   `tests/base_commit.txt` and the Dockerfile). The factory never modifies the clone: every step uses its own
   `git clone --shared` checkout detached at that commit.
2. **Baseline.** The full click suite runs once through the shipped verifier's recorder (2434 passed, 24 skipped, 1 xfailed).
   The passed ids become every task's `pass_to_pass` list.
3. **Analyze.** `analyzer.inventory` parses every module under `src/` with `ast` and lists classes/methods. Each recipe declares
   the seams it hooks into (`Group.resolve_command`, `Option.__init__`, `termui.prompt`, ...). A recipe whose seam is missing at
   the pinned commit is skipped, which lets the same recipes be run on other commits.
4. **Propose.** Recipes (`taskforge/recipes/*.py`) are parameterised generators. Each returns `FeatureSpec`s that hold:
   the requirement document, the reference implementation as *anchored text edits* (an anchor must occur exactly once, otherwise
   the candidate is rejected), the feature tests and the novelty patterns. `quantity-type` produces two variants (`ByteSize`,
   `Frequency`) from the same template, showing parametrisation.
5. **Oracle.** The edits are applied to a fresh checkout; `git diff HEAD` is the reference patch (`solution/solution.patch`).
6. **Gates** (all must pass, otherwise the candidate is logged and dropped):
   * the reference passes its feature tests and the full existing suite (no regression);
   * the same tests fail on the untouched baseline (a handful of "unchanged behaviour" guards may already be green);
   * **mutation testing**: operators (comparison/boolean/constant swaps, `if` negation, loop reversal, `return None`, statement
     deletion) are applied to the lines the patch adds (docstrings, comments, imports and signatures are skipped); a mutant is
     killed if the feature tests fail. Threshold: 85 %;
   * **clarity lint**: every message fragment asserted by the tests and every new keyword parameter must be stated in
     `instruction.md` (or be pre-existing click behaviour, or be text the tests define themselves). This is what keeps the hidden tests
     fair to the solving agent;
   * **novelty**: the feature patterns must not occur at the baseline, at `origin/main`, or anywhere in history (`git grep`, `git log -G`).
7. **Select.** Greedy diversity: tasks are ranked by difficulty and number of behaviour tags, at most one task per subsystem is taken
   first, then tasks without behaviour overlap. (`frequency-type` was already rejected by the mutation gate; it would have lost the
   diversity rule to `byte-size-type` anyway.)
8. **Package + validate.** `package.write_package` writes the Harbor package; `validate_package` runs the package's own
   `tests/verify.py` against an untouched checkout (**nop**) and a checkout with `solution.patch` applied (**oracle**).

## Task package

| file | content |
|---|---|
| `instruction.md` | the only file the solving agent sees: API, behaviour, edge cases, exact error messages, constraints |
| `task.toml` | schema 1.4, `[metadata] base_commit`, recipe, subsystem, difficulty, test counts; timeouts and resources |
| `environment/Dockerfile` | `python:3.13-slim`, clones click, checks out the pinned SHA, `pip install -e . pytest==9.2.0`. The hidden feature tests are **not** in the image (only click's own existing tests are) |
| `tests/test.sh` | runs `/tests/verify.py`, guarantees a `reward.txt` |
| `tests/verify.py` | restores tracked test files from the base commit (the agent cannot edit existing tests), copies in the feature tests, runs pytest with a recorder, computes the reward |
| `tests/{fail_to_pass,pass_to_pass}.json`, `base_commit.txt`, `feature/` | test ids and hidden feature tests |
| `solution/{solution.patch,solve.sh}` | reference patch and `git apply` script (used by the oracle agent) |

**Reward** = 0.0 if any pass-to-pass test fails; otherwise passed fail-to-pass tests / total fail-to-pass tests (so 1.0 means everything passes).

## Design decisions and assumptions

* **Deterministic generation.** The reference solutions, instructions and tests come from reviewed templates, not from model calls at
  generation time. This makes the factory reproducible and cheap, and means no API key is needed to run it. The price is that new
  features need a new recipe (or a new parameterisation); an LLM proposer slot would be the natural extension and is **not** implemented.
* **Anchored edits** make reference patches reproducible and let the factory detect when a seam moved (anchor count != 1).
* **Existing-behaviour constraints** are written into the instructions (for example: `to_info_dict()` must not change) because
  click's own tests check them, and a solver must be told.
* **Why hidden tests are fair**: the clarity lint, plus exact message formats in the instructions.
* **Task variation**: five different subsystems (types, parameters, commands, help rendering, prompts) and different kinds of
  difficulty (exact arithmetic and parsing; interaction with defaults/env/conversion; name resolution with ambiguity and chain mode;
  output formatting; interactive control flow and cross-module plumbing).

## Components, tools and models (declared)

* Python 3.13, pytest 9.2.0, `ast`/`tokenize`/`git` for analysis, Harbor 0.25.0 (`harbor lint` only; see VALIDATION.md).
* **No model is called by the factory.** The recipes' code, instructions and tests were written with the assistance of Claude Sonnet 5.5
  during development and reviewed by running the gates. No third-party task generators were reused.
* Reused: the pallets/click repository (BSD-3-Clause) as the target, the Harbor task format.
