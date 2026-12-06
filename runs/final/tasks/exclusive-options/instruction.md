# Mutually exclusive options

Add an `exclusive_with` keyword argument to `click.Option`.

## API

`exclusive_with` accepts a sequence of option parameter names, for example:

```python
@click.option("--json", exclusive_with=("yaml",))
@click.option("--yaml")
```

Names are the canonical parameter names (`Option.name`), not option spellings such as `--yaml`. The argument defaults to `None`, which means the option has no exclusivity declarations. Store the supplied names so they remain available on the `Option` instance. When no names are supplied, expose an empty tuple on the instance.

## Behavior

After parsing all parameters, validate exclusivity using `Context.get_parameter_source`. A declared option conflicts with a named option when both have a parameter source other than `None` or `ParameterSource.DEFAULT`. This means command-line values, environment variables, default-map values, and prompted values count as supplied; ordinary defaults do not. Determine whether an option was supplied from its source, not its value: explicitly supplying a false flag value or an empty string still counts.

Only validate references that identify options on the command. If an option that declares exclusivity and one of its referenced options are both supplied, fail with a `click.UsageError` whose message is exactly:

```
Options '--json' and '--yaml' are mutually exclusive.
```

Use the long option spelling in the message when available; otherwise use the first option spelling, falling back to the parameter name if it has no spellings. Report the declaring option first and the conflicting option second. Check declarations in command parameter order and each declaration's supplied-name order; the first conflict is the one reported. A declaration is one-way: the named option only conflicts when the declaring option is also supplied. Do not perform this validation while `ctx.resilient_parsing` is true.

All existing tests must keep passing. Do not change `to_info_dict()` output.