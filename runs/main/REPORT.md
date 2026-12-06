# Task factory run: pallets/click @ `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`

Baseline suite: {'passed': 2434, 'skipped': 24, 'xfailed': 1}  |  elapsed 107.7s

| candidate | accepted | f2p | mutation (killed/total) | gates failed | selected | nop | oracle |
|---|---|---|---|---|---|---|---|
| byte-size-type | yes | 89 | 25/27 (0.926) | - | yes | 0.0 | 1.0 |
| frequency-type | NO | 25 | 9/12 (0.75) | mutation_score | no | - | - |
| unique-multiple-option | yes | 25 | 12/12 (1.0) | - | yes | 0.0 | 1.0 |
| group-abbreviations | yes | 24 | 12/14 (0.857) | - | yes | 0.0 | 1.0 |
| option-help-groups | yes | 13 | 5/5 (1.0) | - | yes | 0.0 | 1.0 |
| prompt-max-attempts | yes | 21 | 14/14 (1.0) | - | yes | 0.0 | 1.0 |

## Rejections and notes

* `frequency-type`: mutation score 0.75 < 0.85

## Surviving mutants (test gaps)

* `byte-size-type` src/click/types.py:856 [and->or] `if len(unit) == 1 and unit in self._EXPONENTS:`
* `byte-size-type` src/click/types.py:842 [zero->one] `_EXPONENTS: t.ClassVar[dict[str, int]] = {"": 0, "k": 1, "m": 2, "g": 3, "t": 4, "p": 5}`
* `frequency-type` src/click/types.py:847 [zero->one] `if isinstance(value, int) and not isinstance(value, bool) and value >= 0:`
* `frequency-type` src/click/types.py:847 [ge->gt] `if isinstance(value, int) and not isinstance(value, bool) and value >= 0:`
* `frequency-type` src/click/types.py:848 [return-none] `return value`
* `group-abbreviations` src/click/core.py:2117 [stmt-delete] `matches.sort()`
* `group-abbreviations` src/click/core.py:2108 [for-reverse] `for name in self.list_commands(ctx):`
