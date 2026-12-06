"""Recipe: `Option(help_group=...)`: render options under named headings in `--help`."""
from __future__ import annotations

from .base import Edit, FeatureSpec, Recipe, Seam

CORE = "src/click/core.py"

SIG_ANCHOR = "        show_envvar: bool = False,\n        deprecated: bool | str = False,\n        **attrs: t.Any,\n    ) -> None:\n"
SIG_NEW = "        show_envvar: bool = False,\n        deprecated: bool | str = False,\n        help_group: str | None = None,\n        **attrs: t.Any,\n    ) -> None:\n"
STORE_ANCHOR = "        self.show_envvar = show_envvar\n"
STORE_NEW = "        self.help_group = help_group\n"
FORMAT_ANCHOR = '''        opts = []
        for param in self.get_params(ctx):
            rv = param.get_help_record(ctx)
            if rv is not None and not isinstance(param, Argument):
                opts.append(rv)

        if opts:
            with formatter.section(_("Options")):
                formatter.write_dl(opts)
'''
FORMAT_NEW = '''        opts = []
        grouped: dict[str, list[tuple[str, str]]] = {}
        for param in self.get_params(ctx):
            rv = param.get_help_record(ctx)
            if rv is not None and not isinstance(param, Argument):
                group = getattr(param, "help_group", None)
                if group:
                    grouped.setdefault(group, []).append(rv)
                else:
                    opts.append(rv)

        if opts:
            with formatter.section(_("Options")):
                formatter.write_dl(opts)

        for title, records in grouped.items():
            with formatter.section(title):
                formatter.write_dl(records)
'''

INSTRUCTION = """# Group options under headings in `--help`

Commands with many options produce one long, flat `Options:` list. Add a `help_group` setting to `click.Option`
so related options can be shown under their own headings.

## API

`click.Option(..., help_group=None)` (and `@click.option(..., help_group=...)`) gets a new keyword argument
`help_group`: a heading string, or `None` (default). The value is stored as the attribute `help_group`.

## Rendering rules for `--help`

The options part of a command's help (this applies to `click.Command` and `click.Group`) is rendered as follows.

1. Options whose `help_group` is `None` or an empty string are **ungrouped**. They stay together in the usual
   `Options:` section, in parameter order. The automatic `--help` option is always ungrouped, so the
   `Options:` section is always the first options section.
2. Each distinct non-empty `help_group` value becomes **its own section**, written after the `Options:` section
   and before any `Commands:` section of a group. The section heading is the `help_group` string used
   verbatim followed by a colon (`help_group="Network"` gives `Network:`), formatted like the `Options:` heading
   (title on its own line, entries indented below it).
3. Sections for groups appear in the order in which each group name is first used by the command's
   parameters; options inside a section keep parameter order. Group names are compared exactly
   (case sensitive).
4. Hidden options (`hidden=True`) are never shown. A group whose options are all hidden is not shown at all.
5. Entries are formatted exactly like entries of the `Options:` section (option names, metavar, help text,
   `show_default`, `envvar` and so on); only their section changes.
6. Arguments are not affected, and commands without any `help_group` render exactly as before.

## Constraints

* The output of `Option.to_info_dict()` must **not** change (do not add a key for `help_group`); existing tests
  check it.
* All existing tests must keep passing and existing behaviour must not change.
"""

TESTS = '''import click
from click.testing import CliRunner


def sections(output):
    """Map section title -> list of stripped entry lines, in output order."""
    result = {}
    current = None
    for line in output.splitlines():
        if line and not line.startswith(" ") and line.endswith(":") and not line.startswith("Usage"):
            current = line[:-1]
            result[current] = []
        elif current is not None and line.strip():
            result[current].append(line.strip())
    return result


def names(entries):
    return [e.split()[0] for e in entries]


def make(*options, **command_kwargs):
    @click.command(**command_kwargs)
    def cli():
        pass

    cli.params.extend(options)
    return cli


def test_attribute():
    assert click.Option(["--a"]).help_group is None
    assert click.Option(["--a"], help_group="Net").help_group == "Net"


def test_no_groups_renders_as_before():
    cli = make(click.Option(["--a"], help="A"), click.Option(["--b"], help="B"))
    result = CliRunner().invoke(cli, ["--help"])
    assert list(sections(result.output)) == ["Options"]
    assert names(sections(result.output)["Options"]) == ["--a", "--b", "--help"]


def test_grouped_options_get_their_own_sections():
    cli = make(
        click.Option(["--host"], help="Host", help_group="Network"),
        click.Option(["--verbose"], is_flag=True, help="Chatty"),
        click.Option(["--port"], type=int, help="Port", help_group="Network"),
        click.Option(["--user"], help="User", help_group="Auth"),
    )
    result = CliRunner().invoke(cli, ["--help"])
    assert result.exit_code == 0
    secs = sections(result.output)
    assert list(secs) == ["Options", "Network", "Auth"]
    assert names(secs["Options"]) == ["--verbose", "--help"]
    assert names(secs["Network"]) == ["--host", "--port"]
    assert names(secs["Auth"]) == ["--user"]


def test_entries_are_formatted_like_normal_entries():
    cli = make(click.Option(["--port", "-p"], type=int, default=80, show_default=True, help="Port number", help_group="Net"))
    secs = sections(CliRunner().invoke(cli, ["--help"]).output)
    (entry,) = secs["Net"]
    assert entry.startswith("-p, --port INTEGER")
    assert "Port number" in entry
    assert "[default: 80]" in entry


def test_group_order_is_first_use_order():
    cli = make(
        click.Option(["--z1"], help_group="Zeta"),
        click.Option(["--a1"], help_group="Alpha"),
        click.Option(["--z2"], help_group="Zeta"),
    )
    secs = sections(CliRunner().invoke(cli, ["--help"]).output)
    assert list(secs) == ["Options", "Zeta", "Alpha"]
    assert names(secs["Zeta"]) == ["--z1", "--z2"]


def test_group_names_are_case_sensitive_and_verbatim():
    cli = make(click.Option(["--a"], help_group="net"), click.Option(["--b"], help_group="Net"), click.Option(["--c"], help_group="  odd name! "))
    result = CliRunner().invoke(cli, ["--help"])
    secs = sections(result.output)
    assert "net" in secs and "Net" in secs
    assert "  odd name! :" in result.output.splitlines()


def test_empty_string_means_ungrouped():
    cli = make(click.Option(["--a"], help_group=""), click.Option(["--b"], help_group=None))
    secs = sections(CliRunner().invoke(cli, ["--help"]).output)
    assert list(secs) == ["Options"]
    assert names(secs["Options"]) == ["--a", "--b", "--help"]


def test_hidden_options_are_omitted_and_empty_groups_vanish():
    cli = make(
        click.Option(["--secret"], hidden=True, help_group="Internal"),
        click.Option(["--shown"], help_group="Public"),
        click.Option(["--also-hidden"], hidden=True, help_group="Public"),
    )
    secs = sections(CliRunner().invoke(cli, ["--help"]).output)
    assert list(secs) == ["Options", "Public"]
    assert names(secs["Public"]) == ["--shown"]


def test_help_option_stays_in_options_even_if_everything_else_is_grouped():
    cli = make(click.Option(["--a"], help_group="G"))
    secs = sections(CliRunner().invoke(cli, ["--help"]).output)
    assert names(secs["Options"]) == ["--help"]
    assert names(secs["G"]) == ["--a"]


def test_groups_come_before_commands_section():
    @click.group()
    @click.option("--debug", is_flag=True, help="Debug", help_group="Developer")
    def cli(debug):
        pass

    @cli.command()
    def run():
        """Run it."""

    result = CliRunner().invoke(cli, ["--help"])
    secs = sections(result.output)
    assert list(secs) == ["Options", "Developer", "Commands"]
    assert names(secs["Developer"]) == ["--debug"]
    assert secs["Commands"][0].startswith("run")


def test_decorator_and_arguments():
    @click.command()
    @click.argument("name")
    @click.option("--shout", is_flag=True, help_group="Style")
    def cli(name, shout):
        click.echo(name.upper() if shout else name)

    result = CliRunner().invoke(cli, ["--help"])
    assert list(sections(result.output)) == ["Options", "Style"]
    assert "Usage: cli [OPTIONS] NAME" in result.output
    assert CliRunner().invoke(cli, ["--shout", "bob"]).output == "BOB\\n"


def test_option_behaviour_unchanged():
    @click.command()
    @click.option("--n", type=int, default=3, help_group="G")
    def cli(n):
        click.echo(n)

    assert CliRunner().invoke(cli, []).output == "3\\n"
    assert CliRunner().invoke(cli, ["--n", "9"]).output == "9\\n"


def test_info_dict_unchanged():
    plain = click.Option(["--t"], help="x").to_info_dict()
    assert click.Option(["--t"], help="x", help_group="G").to_info_dict() == plain
    assert "help_group" not in plain


def test_sections_are_formatted_like_options_section():
    cli = make(click.Option(["--a"], help="first", help_group="G"))
    lines = CliRunner().invoke(cli, ["--help"]).output.splitlines()
    i = lines.index("G:")
    assert lines[i + 1].startswith("  --a")
    assert lines[i - 1] == ""
'''


class HelpGroupsRecipe(Recipe):
    name = "option-help-groups"
    subsystem = "help"
    seams = [Seam(CORE, "Command.format_options"), Seam(CORE, "Option.__init__"), Seam(CORE, "Option.get_help_record")]

    def build(self, inventory) -> list[FeatureSpec]:
        return [FeatureSpec(
            task_id="option-help-groups", title="Option(help_group=...)", recipe=self.name,
            subsystem="help", behaviours=["help-rendering", "section-ordering", "hidden-option-rule", "group-and-command-help"],
            instruction=INSTRUCTION,
            edits=[Edit(CORE, SIG_ANCHOR, SIG_NEW, "replace"), Edit(CORE, STORE_ANCHOR, STORE_NEW, "after"),
                   Edit(CORE, FORMAT_ANCHOR, FORMAT_NEW, "replace")],
            test_source=TESTS, novelty_patterns=[r"help_group"], difficulty="medium",
        )]
