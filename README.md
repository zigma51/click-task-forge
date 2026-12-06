# Click Task Forge: automated Harbor task factory for `pallets/click` (Track 1)

Generates **five distinct feature-implementation tasks** from one repository
([`pallets/click`](https://github.com/pallets/click), pinned to `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`, version 8.5.1)
and packages each as a Harbor 0.25.x task (`task.toml`, `instruction.md`, `environment/Dockerfile`, `tests/`, `solution/`).
Every task goes through gates (reference solution, no regressions, tests fail on the baseline, mutation testing,
clarity lint, novelty check) and is validated with the nop / oracle matrix before it is accepted.

| task | subsystem | what the agent must build | feature tests | mutation kill rate |
|---|---|---|---|---|
| `byte-size-type` | types | `click.ByteSize(binary=False)` parameter type (SI/IEC units, exact arithmetic) | 89 | 25/27 |
| `unique-multiple-option` | parameters | `Option(multiple=True, unique=True / "error")` | 25 | 12/12 |
| `group-abbreviations` | commands | `Group(allow_abbrev=True)` unique-prefix subcommands | 24 | 12/14 |
| `option-help-groups` | help | `Option(help_group=...)` headings in `--help` | 13 | 5/5 |
| `prompt-max-attempts` | prompts | `click.prompt(max_attempts=)` and `Option(prompt_max_attempts=)` | 21 | 14/14 |

No bug fixes, no modified starting repo (the factory only ever edits throw-away checkouts to build the reference patch),
and none of the features exist upstream (checked against upstream HEAD and history at generation time).

## Quick start

```bash
# 1. a local clone of click (any depth, needs the baseline commit and origin/main for the novelty check)
git clone https://github.com/pallets/click.git /tmp/click

# 2. environment: python >= 3.10, pytest 9.2.0, click's own requirements
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt && pip install -e /tmp/click

# 3. run the factory (about 2 minutes, no network and no API key needed after the clone)
python -m taskforge run --repo /tmp/click --commit cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 \
       --out runs/main/tasks --python "$(which python)"
python -m taskforge.report runs/main/forge_report.json     # writes runs/main/REPORT.md

# 4. tests of the factory itself, and harbor lint
python -m pytest tests -q
pip install harbor==0.25.0 && harbor lint --ignore shared-verifier runs/main/tasks/*
```

`make all` runs steps 3 and 4. A `Dockerfile` for the factory itself is included (`docker build -t taskforge .`).

### Model-driven generation (optional)

```bash
cp .env.example .env && edit .env      # GROQ_API_KEY=... (or GEMINI_API_KEY with --llm gemini, ANTHROPIC_API_KEY with --llm anthropic); .env is git-ignored
python -m taskforge run --repo /tmp/click --commit cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 \
       --out runs/llm/tasks --python "$(which python)" --llm groq --llm-candidates 6 --llm-only
```

The model proposes and drafts features; the same gates accept or reject them (up to 2 repair rounds each). Untested against a real
endpoint, see TECHNICAL.md.

## Running a generated task with Harbor

```bash
harbor run -p runs/main/tasks/byte-size-type -a nop    -k 1 -o jobs --no-delete -y   # expect reward 0.0
harbor run -p runs/main/tasks/byte-size-type -a oracle -k 1 -o jobs --no-delete -y   # expect reward 1.0
```

See `VALIDATION.md` for exactly what has and has not been executed (**Docker was not available where this was built**).

## Layout

```
taskforge/            the factory (recipes, analyzer, gates, packaging, pipeline, CLI, report)
taskforge/recipes/    five recipe modules: reference edits + instruction text + feature tests per feature
taskforge/assets/verify.py   verifier shipped inside every task (/tests/verify.py)
runs/main/tasks/      the five generated Harbor task packages (sample output)
runs/final/            SUBMITTED SET: 4 model-generated + 1 recipe task (tasks/, assembled_report.json)
runs/hybrid/           recorded hybrid run (2 model-generated + 3 recipe tasks): tasks/, forge_report.json
runs/main/            forge_report.json, REPORT.md, negative_control.json (validation evidence)
tests/                unit tests for the factory
TECHNICAL.md  VALIDATION.md  docs/
```

## Licensing

The starting repository, pallets/click, is BSD-3-Clause; every `task.toml` records it under `[metadata] license`. The reference
patches are derivative of click and carry the same licence. The factory code is the team's own work.

## Hybrid run (model-generated tasks)

```bash
export AICREDITS_API_KEY=...   # or put it in .env
python -m taskforge run --repo ../click-upstream --commit cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 \
  --out runs/hybrid --python "$(which python)" --llm aicredits --llm-model openai/gpt-6-luna --llm-candidates 10
```

Model-generated tasks take precedence in selection; recipes are the keyless fallback. See VALIDATION.md for the recorded result.

### Combining recorded runs

```bash
python -m taskforge assemble --repo ../click-upstream --commit cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 \
  --from runs/llm/tasks8 runs/llm/tasks10 --out runs/final --python "$(which python)" --count 5 --min-model 4
```
