"""Recipe: `Group(allow_abbrev=True)`: accept an unambiguous prefix of a subcommand name."""
from __future__ import annotations

from .base import Edit, FeatureSpec, Recipe, Seam

CORE = "src/click/core.py"

SIG_ANCHOR = ("        chain: bool = False,\n        result_callback: t.Callable[..., t.Any] | None = None,\n"
              "        **kwargs: t.Any,\n    ) -> None:\n        super().__init__(name, **kwargs)\n")
SIG_NEW = ("        chain: bool = False,\n        allow_abbrev: bool = False,\n        result_callback: t.Callable[..., t.Any] | None = None,\n"
           "        **kwargs: t.Any,\n    ) -> None:\n        super().__init__(name, **kwargs)\n")
STORE_ANCHOR = "        self.no_args_is_help = no_args_is_help\n        self.invoke_without_command = invoke_without_command\n"
STORE_NEW = "        self.allow_abbrev = allow_abbrev\n"
RESOLVE_ANCHOR = "        # If we don't find the command we want to show an error message\n        # to the user that it was not provided.  However, there is\n"
RESOLVE_NEW = '''        # Optionally accept an unambiguous prefix of a visible command name.
        if cmd is None and self.allow_abbrev and cmd_name:
            matches = []

            for name in self.list_commands(ctx):
                if not name.startswith(cmd_name):
                    continue

                candidate = self.get_command(ctx, name)

                if candidate is not None and not candidate.hidden:
                    matches.append(name)

            matches.sort()

            if len(matches) == 1:
                cmd_name = matches[0]
                cmd = self.get_command(ctx, cmd_name)
            elif matches and not ctx.resilient_parsing:
                ctx.fail(
                    _("Ambiguous command {name!r}. Could be: {options}.").format(
                        name=cmd_name, options=", ".join(matches)
                    )
                )

'''

INSTRUCTION = """# Let groups accept abbreviated subcommand names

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
"""

TESTS = '''import click
import pytest
from click.testing import CliRunner


def make_cli(**kwargs):
    @click.group(**kwargs)
    def cli():
        ctx = click.get_current_context()
        click.echo(f"invoked={ctx.invoked_subcommand}")

    for name in ("status", "stash", "push", "pull", "add", "add-all"):
        cli.add_command(click.Command(name, callback=lambda n=name: click.echo(f"ran {n}")))

    cli.add_command(click.Command("secret", callback=lambda: click.echo("ran secret"), hidden=True))
    return cli


def run(args, **kwargs):
    return CliRunner().invoke(make_cli(**kwargs), args)


def test_default_requires_full_names():
    result = run(["stat"])
    assert result.exit_code == 2
    assert "No such command 'stat'." in result.output
    assert run(["status"]).output.endswith("ran status\\n")


def test_attribute_defaults():
    assert click.Group().allow_abbrev is False
    assert click.Group(allow_abbrev=True).allow_abbrev is True


@pytest.mark.parametrize(
    ("typed", "full"),
    [("stat", "status"), ("stas", "stash"), ("pus", "push"), ("pul", "pull"), ("add-", "add-all"), ("status", "status"),
     ("s", None), ("p", None)],
)
def test_unique_prefix_resolves(typed, full):
    result = run([typed], allow_abbrev=True)
    if full is None:
        assert result.exit_code == 2
        assert "Ambiguous command" in result.output
    else:
        assert result.exit_code == 0
        assert f"invoked={full}" in result.output
        assert result.output.endswith(f"ran {full}\\n")


def test_exact_name_wins_over_longer_names():
    result = run(["add"], allow_abbrev=True)
    assert result.exit_code == 0
    assert "invoked=add\\n" in result.output
    assert result.output.endswith("ran add\\n")


def test_ambiguous_message_lists_sorted_candidates():
    result = run(["st"], allow_abbrev=True)
    assert result.exit_code == 2
    assert "Ambiguous command 'st'. Could be: stash, status." in result.output

    result = run(["pu"], allow_abbrev=True)
    assert "Ambiguous command 'pu'. Could be: pull, push." in result.output


def test_ambiguity_with_prefix_of_exact_sibling_names():
    result = run(["a"], allow_abbrev=True)
    assert result.exit_code == 2
    assert "Ambiguous command 'a'. Could be: add, add-all." in result.output


def test_no_match_is_no_such_command():
    result = run(["zzz"], allow_abbrev=True)
    assert result.exit_code == 2
    assert "No such command 'zzz'." in result.output


def test_empty_token_never_matches():
    result = run([""], allow_abbrev=True)
    assert result.exit_code == 2
    assert "No such command ''." in result.output


def test_hidden_commands_do_not_match_by_prefix_but_run_by_name():
    result = run(["sec"], allow_abbrev=True)
    assert result.exit_code == 2
    assert "No such command 'sec'." in result.output
    result = run(["secret"], allow_abbrev=True)
    assert result.exit_code == 0
    assert result.output.endswith("ran secret\\n")


def test_hidden_commands_are_not_listed_as_candidates():
    @click.group(allow_abbrev=True)
    def cli():
        pass

    cli.add_command(click.Command("serve", callback=lambda: None))
    cli.add_command(click.Command("setup", callback=lambda: None, hidden=True))
    cli.add_command(click.Command("shell", callback=lambda: None))
    result = CliRunner().invoke(cli, ["s"])
    assert "Could be: serve, shell." in result.output


def test_token_normalize_func():
    result = CliRunner().invoke(make_cli(allow_abbrev=True, context_settings={"token_normalize_func": str.lower}), ["PUS"])
    assert result.exit_code == 0
    assert result.output.endswith("ran push\\n")
    result = CliRunner().invoke(make_cli(allow_abbrev=True, context_settings={"token_normalize_func": str.lower}), ["ST"])
    assert "Ambiguous command 'st'. Could be: stash, status." in result.output


def test_case_sensitive_without_normalisation():
    result = run(["PUS"], allow_abbrev=True)
    assert result.exit_code == 2
    assert "No such command 'PUS'." in result.output


def test_chain_resolves_each_token():
    @click.group(chain=True, allow_abbrev=True)
    def cli():
        pass

    for name in ("build", "deploy", "test"):
        cli.add_command(click.Command(name, callback=lambda n=name: click.echo(f"ran {n}")))

    result = CliRunner().invoke(cli, ["bu", "te", "dep"])
    assert result.exit_code == 0
    assert result.output == "ran build\\nran test\\nran deploy\\n"


def test_command_collection():
    g1 = click.Group("g1", commands={"alpha": click.Command("alpha", callback=lambda: click.echo("alpha"))})
    g2 = click.Group("g2", commands={
        "beta": click.Command("beta", callback=lambda: click.echo("beta")),
        "alphabet": click.Command("alphabet", callback=lambda: click.echo("alphabet")),
    })
    cli = click.CommandCollection(sources=[g1, g2], allow_abbrev=True)
    assert CliRunner().invoke(cli, ["be"]).output == "beta\\n"
    result = CliRunner().invoke(cli, ["alp"])
    assert result.exit_code == 2
    assert "Ambiguous command 'alp'. Could be: alpha, alphabet." in result.output
    assert CliRunner().invoke(cli, ["alpha"]).output == "alpha\\n"


def test_resilient_parsing_does_not_raise_for_ambiguity():
    cli = make_cli(allow_abbrev=True)
    ctx = cli.make_context("cli", ["st"], resilient_parsing=True)
    assert cli.resolve_command(ctx, ["st"]) == (None, None, [])


def test_resolve_command_returns_full_name():
    cli = make_cli(allow_abbrev=True)
    ctx = cli.make_context("cli", ["pus", "x"], resilient_parsing=True)
    name, command, rest = cli.resolve_command(ctx, ["pus", "x"])
    assert name == "push"
    assert command is cli.commands["push"]
    assert rest == ["x"]


def test_help_and_options_still_work():
    result = run(["--help"], allow_abbrev=True)
    assert result.exit_code == 0
    assert "Commands:" in result.output
    result = run(["--nope"], allow_abbrev=True)
    assert result.exit_code == 2
    assert "No such option '--nope'." in result.output


def test_info_dict_unchanged():
    plain = click.Group("g").to_info_dict(click.Context(click.Group("g")))
    flagged = click.Group("g", allow_abbrev=True).to_info_dict(click.Context(click.Group("g", allow_abbrev=True)))
    assert plain == flagged
'''


class GroupAbbrevRecipe(Recipe):
    name = "group-abbreviations"
    subsystem = "commands"
    seams = [Seam(CORE, "Group.resolve_command"), Seam(CORE, "Group.__init__"), Seam(CORE, "Command.hidden")]

    def build(self, inventory) -> list[FeatureSpec]:
        return [FeatureSpec(
            task_id="group-abbreviations", title="Group(allow_abbrev=True)", recipe=self.name,
            subsystem="commands", behaviours=["prefix-resolution", "ambiguity-error", "hidden-command-rule", "chain-interaction", "token-normalisation"],
            instruction=INSTRUCTION,
            edits=[Edit(CORE, SIG_ANCHOR, SIG_NEW, "replace"), Edit(CORE, STORE_ANCHOR, STORE_NEW, "after"),
                   Edit(CORE, RESOLVE_ANCHOR, RESOLVE_NEW, "before")],
            test_source=TESTS, novelty_patterns=[r"allow_abbrev"], difficulty="hard",
        )]
