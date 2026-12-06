# Merge environment and command-line values for multiple options

Add an opt-in `merge_envvar` keyword argument to `click.Option`.

## API and behavior

- `merge_envvar` defaults to `False`, preserving Click's existing value-replacement behavior. It is supported only when `multiple=True`. Constructing an option with `merge_envvar=True` and `multiple=False` must raise `ValueError` with exactly this message: `merge_envvar is only supported for multiple options.`
- For a `multiple=True` option with `merge_envvar=True`, when the option has a command-line value and an environment-variable value, combine them with all environment values first and all command-line values second. Convert the combined value through the option's normal type processing.
- Use Click's normal environment-variable splitting for the option's type. Do not implement a separate splitter.
- If only the environment variable supplies a value, retain the existing environment-only behavior. If only the command line supplies a value, retain the existing command-line-only behavior.
- An empty or whitespace-only environment value for a whitespace-splitting type contributes no values; it must not add an empty-string item to the result.
- A default-map value or declared default is not an environment value to merge. If there is no command-line value, retain Click's existing precedence and result for environment variables, default maps, and declared defaults.
- If both environment and command-line values are merged, retain `ParameterSource.COMMANDLINE` as the parameter source. Environment-only and default-map-only results must retain their existing source tracking.
- The new behavior applies only to options; do not change argument behavior.

## Required tests and constraints

The tests will check environment-first ordering, type conversion, normal environment splitting (including a custom type splitter), environment-only and command-line-only use, empty environment values, source tracking, defaults and default maps, the default opt-out behavior, and rejection of `merge_envvar=True` for a non-multiple option with the exact error message above.

All existing tests must keep passing. Do not change `to_info_dict()` output.