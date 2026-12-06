# Exclude already-selected choices from multiple-option completion

Add an opt-in setting to `click.Choice` that omits values already selected for a multiple option from shell completion suggestions.

## API

- Add the constructor argument `exclude_selected: bool = False` after `case_sensitive`:
  `Choice(choices, case_sensitive=True, exclude_selected=False)`.
- Store the value as `Choice.exclude_selected`.
- The default is `False`. Do not change the existing behavior of ordinary `Choice` completion or repeated values unless this setting is enabled.

## Completion behavior

When `exclude_selected` is true, `Choice.shell_complete` must omit a choice if all of the following apply:

1. The parameter requesting completion is an option (`param.param_type_name == "option"`).
2. The option is multiple (`param.multiple` is true).
3. The choice is already present in `ctx.params[param.name]`.

Treat a missing or `None` value in `ctx.params` as no selections. Multiple-option values are normally a tuple or list; if a scalar value is supplied, treat it as one selected value. Compare selected values using `normalize_choice` with the current context, just as choice values are normalized. This must work with case-insensitive choices, context token normalization, and non-string choice values such as enums.

Filtering must not change the existing completion behavior for single options or non-option parameters, even when `exclude_selected` is true. Apply the existing incomplete-prefix matching to the remaining choices, preserving their order and any duplicate suggestions that remain. Preserve the existing output normalization behavior. Do not change how `Choice.convert` handles repeated values.

## Compatibility and constraints

- Do not add a new error condition or error message for this feature; existing choice conversion and error behavior remain unchanged.
- Do not change `Choice.to_info_dict()` output. In particular, `exclude_selected` must not appear in that output.
- All existing tests must keep passing.
- Do not import heavy modules at module level; preserve Click's light-import behavior.

The tests check the default and opt-in behavior, multiple and single options, missing and `None` values, scalar existing values, case-insensitive and context-normalized matching, enum values, prefix matching and ordering, duplicate suggestions, `to_info_dict()` compatibility, and normal repeated-option parsing through `CliRunner`.