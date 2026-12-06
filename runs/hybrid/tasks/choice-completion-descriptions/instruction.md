# Choice-specific descriptions in shell completions

Add an optional `descriptions` argument to `click.Choice` with this API:

```python
click.Choice(choices, case_sensitive=True, descriptions=None)
```

`descriptions` must be `None` or a mapping from the **original choice values** to descriptive strings. For example, `click.Choice(["red", "blue"], descriptions={"red": "Warm color"})` associates help text with `"red"`. The mapping is copied when the `Choice` is constructed. Passing a non-mapping value other than `None` must raise `TypeError` with exactly this message: `"'descriptions' must be a mapping or None."`

When `Choice.shell_complete` returns a completion for a choice with a description, the resulting `CompletionItem.help` must be that description. A choice absent from the mapping, or any choice when `descriptions` is `None`, must have `help is None`. An explicitly supplied empty string remains `help == ""`. Look up descriptions by the original choice value, not by its normalized completion string; this must work when completion is case-insensitive.

Descriptions affect completion metadata only. Keep the existing choice completion values, ordering, prefix matching, case-sensitivity behavior, accepted values, and conversion behavior unchanged. In particular, choices without descriptions must complete exactly as before. Do not change `CompletionItem` formatting or shell protocols: the help metadata must be present on completion items regardless of shell, and shells may continue to decide whether and how to display it.

Do not add descriptions to `Choice.to_info_dict()` output. Keep all existing tests passing. The new behavior must not require network access or add heavy module-level imports.