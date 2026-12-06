# Validation evidence

Run: `python -m taskforge run ...` on pallets/click `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` (8.5.1), Python 3.13.
Full machine-readable record: `runs/main/forge_report.json`; rendered table and surviving mutants: `runs/main/REPORT.md`.

## What was executed

| check | result |
|---|---|
| baseline click suite at the pinned commit | 2434 passed, 24 skipped, 1 xfailed |
| 6 candidates proposed (5 recipes) | 5 accepted, 1 rejected (`frequency-type`: mutation kill rate 0.75 < 0.85, see below) |
| reference solution passes its feature tests and every existing test | all 5 selected tasks |
| feature tests on the untouched baseline | fail (0 to 2 "unchanged behaviour" guard tests per task are green on the baseline by design) |
| **nop** (verifier on the unchanged repo) | reward **0.0** for all 5 |
| **oracle** (verifier after `git apply solution.patch`) | reward **1.0** for all 5 |
| mutation testing | `byte-size-type` 25/27, `unique-multiple-option` 12/12, `group-abbreviations` 12/14, `option-help-groups` 5/5, `prompt-max-attempts` 14/14 |
| clarity lint, novelty check | pass for all 5 |
| `harbor lint --ignore shared-verifier runs/main/tasks/*` (Harbor 0.25.0) | no findings |
| unit tests of the factory (`pytest tests`) | 11 passed |

### Negative control (a wrong solution must not score 1.0)

One line of each reference patch is mutated and the shipped verifier is run on the result (`scripts/negative_control.py`):

| task | mutated line | feature tests passed | regressions | reward |
|---|---|---|---|---|
| byte-size-type | `src/click/types.py:858` | 88/89 | 0 | 0.989 |
| group-abbreviations | `src/click/core.py:2122` | 20/24 | 0 | 0.833 |
| option-help-groups | `src/click/core.py:1304` | 3/13 | 11 | 0.000 |
| prompt-max-attempts | `src/click/termui.py:276` | 14/21 | 3 | 0.000 |
| unique-multiple-option | `src/click/core.py:3704` | 14/25 | 0 | 0.560 |

Reward is partial when only feature tests fail and 0.0 as soon as an existing test fails, as specified.

### Failure cases and manual fixes (documented as required)

Development of the factory itself produced these rejections, each caught by a gate:

* `byte-size-type`, first version: importing `re` and `fractions` at module level broke click's `tests/test_imports.py::test_light_imports`
  (**no_regressions** gate). Fix: lazy imports inside `convert()` in the reference solution.
* `group-abbreviations`: a feature test asserted the wrong wording of click's existing "No such option" message (oracle gate). Fix: the test.
* First clarity-lint version flagged text produced by the tests themselves (for example `ran add`); the lint now ignores strings
  the test file defines and pre-existing click messages.
* The first mutation operator set produced zero mutants for `option-help-groups` (score `None`, gate failed); control-flow operators
  (`if` negation, loop reversal, statement deletion, `return None`) were added.
* `frequency-type` (current run): survivors show the passthrough branch for `int` values is untested
  (`return value` -> `return None`, `>= 0` boundary). Rejected rather than patched, which is the factory's intended behaviour.
* Surviving mutants in selected tasks are listed in `runs/main/REPORT.md`; the two in `group-abbreviations` (`matches.sort()` deletion,
  loop reversal) are equivalent mutants (`list_commands` is already sorted, and the final `sort()` makes the loop order irrelevant).

## What was NOT executed (honest limitations)

* **No Docker daemon was available in the build environment**, so `harbor run` (nop and oracle, with the Dockerfile build) was never run.
  The nop/oracle numbers above come from running the package's own `tests/verify.py` (the file `test.sh` calls) against local checkouts
  with the same pinned commit and Python 3.13. The Dockerfile follows the Harbor layout (`/app`, `/tests`, `/solution`, `/logs/verifier`)
  and passes `harbor lint`, but has not been built. Please run the two `harbor run` commands in the README where Docker is available.
* No LLM agent was run against the tasks, so task difficulty (pass rate) is not measured.
* **Model-driven stage, measured results.** (1) `qwen/qwen3.7-flash:free` via BazaarLink: 0 of 7 drafts passed the gates (anchors that did not match click's source, syntax errors). (2) `openai/gpt-6-luna` via AICredits, hybrid run (`runs/hybrid/`, 6 recipe + 10 model candidates, up to 2 repair rounds each): 16 candidates evaluated, 7 accepted by all gates (5 recipe, 2 model), selection of 5 = 2 model-generated (`merge-multiple-option-sources`, `choice-completion-descriptions`, accepted after 2 and 1 repair rounds) + 3 recipe tasks; every selected task validated with nop 0.0 and oracle 1.0. Model candidates rejected by the gates: 8 of 10 (reference solution failing its own tests, anchors not matching click's source, mutation score 0.76 and 0.762 below 0.85). The gates rejected every unsound model draft, so no unvalidated model output reached a package. Model output is non-deterministic: a rerun may select different tasks, so the submitted `runs/hybrid/` is the recorded run.
* The baseline was run on one Python version (3.13); the container uses `python:3.13-slim`.
* Mutation operators are text-level and the mutants that remain are not classified as equivalent automatically.
* `harbor lint` rule `shared-verifier` is ignored on purpose: tests must run in the agent's container to check the agent's edits to `/app`.


## Submitted set (`runs/final/`): 4 model-generated + 1 recipe

`python -m taskforge assemble --from runs/llm/tasks8 runs/llm/tasks10 --out runs/final --count 5 --min-model 4` re-validated every package from two recorded runs
at the pinned commit (nop 0.0, oracle 1.0 for all 7) and selected 5: **four model-generated tasks** (`exclusive-options`, `exclude-selected-choice-completions`,
`choice-completion-descriptions`, `merge-multiple-option-sources`) and one recipe task (`group-abbreviations`). Provenance is recorded per task in `runs/final/assembled_report.json`.

* Source runs, both with `openai/gpt-6-luna` (AICredits): a model-only run (6 candidates; `exclusive-options` and `exclude-selected-choice-completions` accepted after 2 repair rounds each) and the hybrid run in `runs/hybrid/` (`choice-completion-descriptions` after 1 repair, `merge-multiple-option-sources` after 2). The model-only run's own report file was overwritten by a later run, so its evidence is the console log and the re-validation above; the hybrid run's full report is `runs/hybrid/forge_report.json`.
* Every model task passed all gates when it was generated (oracle tests pass, feature tests fail on baseline, no regressions, mutation score >= 0.85, clarity, novelty).
* Variation: two tasks sit in the completion subsystem (descriptions vs excluding selected values) and two in parameters (exclusive options vs merging environment and command-line values). Their behaviours differ, but variation inside one subsystem is weaker than across subsystems. The recipe-only set in `runs/main/` is more spread across subsystems.
* Model output is non-deterministic: rerunning the model stage can select different tasks.


## Real Harbor run (Harbor 0.25.0, Docker Desktop, 2026-12-06)

`harbor run -p runs/final/tasks/<task> -a nop|oracle -k 1` on all five submitted tasks:

| task | nop | oracle |
|---|---|---|
| exclusive-options | 0.0 | 1.0 |
| exclude-selected-choice-completions | 0.0 | 1.0 |
| choice-completion-descriptions | 0.0 | 1.0 |
| merge-multiple-option-sources | 0.0 | 1.0 |
| group-abbreviations | 0.0 | 1.0 |

The first oracle run scored 0.0: the image lacked `less`, so 24 `test_echo_via_pager` tests regressed. Installing `less` in each task Dockerfile fixed it; all ten runs above are on the fixed images.
