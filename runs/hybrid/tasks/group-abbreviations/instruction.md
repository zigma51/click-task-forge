# Let groups accept abbreviated subcommand names

With `git`-style tools users type `git sta` and expect `status`. Click requires the full subcommand name. Add an
opt-in `allow_abbrev` setting to `click.Group` so a unique prefix of a subcommand name selects that subcommand.

## API

`click.Group(..., allow_abbrev=False)` gets a new keyword argument `allow_abbrev` (default `False`, which keeps
today's behaviour exactly). The value is stored as the attribute `allow_abbrev`. It is available through the
`@click.group(...)` decorator and on subclasses such as `click.CommandCollection`.

## Behaviour when `allow_abbrev=True`

When the first remaining argument names no command exactly, the group looks at its subcommands:

1. **Exact names always win.** If a command with exactly the typed name exists it is used, even when it is also a
   prefix of other commands (`add` runs `add`, not "ambiguous", when both `add` and `add-all` exist).
2. **Token normalisation first.** If the context has a `token_normalize_func`, the typed token is normalised
   first (this is already what happens for exact lookup); prefixes are matched with the normalised token.
3. **Prefix match.** A command matches if its name (as returned by `list_commands(ctx)`) starts with the typed
   token. Matching is case-sensitive. **Hidden commands (`hidden=True`) never match by prefix**, although they can
   still be run by their exact name. An empty token never matches by prefix.
4. **Exactly one match:** that command is run. Its **full** name is used everywhere a command name is exposed,
   for example `ctx.invoked_subcommand` and the name passed to the subcommand context. This also works for
   chained groups (`chain=True`), where each token is resolved independently.
5. **More than one match:** fail with a usage error (exit code 2) whose message is
   `Ambiguous command {name!r}. Could be: {names}.` where `{name}` is the typed token (after normalisation) and
   `{names}` are the matching command names in alphabetical order joined by `, `. Example:
   `Ambiguous command 'st'. Could be: stash, status.`. When `ctx.resilient_parsing` is true (shell completion)
   an ambiguous token must **not** raise; the lookup simply stays unresolved, so `resolve_command` returns
   `(None, None, remaining_args)`.
6. **No match:** the existing `No such command {name!r}.` error is raised, exactly as before.

With `allow_abbrev=False` nothing changes: `stat` is "No such command 'stat'.".

## Constraints

* Do not change the output of `Group.to_info_dict()` (existing tests check it).
* All existing tests must keep passing and existing behaviour must not change.
