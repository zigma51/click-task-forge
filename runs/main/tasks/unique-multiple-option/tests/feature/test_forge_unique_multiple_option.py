import click
import pytest
from click.testing import CliRunner


def _run(unique, args, **option_kwargs):
    @click.command()
    @click.option("--tag", multiple=True, unique=unique, **option_kwargs)
    def cli(tag):
        click.echo(repr(tag))

    return CliRunner().invoke(cli, args)


def test_default_behaviour_unchanged():
    result = _run(False, ["--tag", "a", "--tag", "b", "--tag", "a"])
    assert result.output == "('a', 'b', 'a')\n"


def test_unique_removes_duplicates_and_keeps_order():
    result = _run(True, ["--tag", "b", "--tag", "a", "--tag", "b", "--tag", "c", "--tag", "a"])
    assert result.exit_code == 0
    assert result.output == "('b', 'a', 'c')\n"


def test_unique_no_values():
    assert _run(True, []).output == "()\n"


def test_unique_single_value():
    assert _run(True, ["--tag", "x"]).output == "('x',)\n"


def test_unique_compares_converted_values():
    @click.command()
    @click.option("--n", multiple=True, type=int, unique=True)
    def cli(n):
        click.echo(repr(n))

    result = CliRunner().invoke(cli, ["--n", "1", "--n", "01", "--n", "2", "--n", "+2"])
    assert result.output == "(1, 2)\n"


def test_unique_with_case_insensitive_choice():
    @click.command()
    @click.option("--c", multiple=True, type=click.Choice(["a", "b"], case_sensitive=False), unique=True)
    def cli(c):
        click.echo(repr(c))

    result = CliRunner().invoke(cli, ["--c", "A", "--c", "a", "--c", "B"])
    assert result.output == "('a', 'b')\n"


def test_unique_with_nargs_compares_whole_tuples():
    @click.command()
    @click.option("--pair", multiple=True, nargs=2, unique=True)
    def cli(pair):
        click.echo(repr(pair))

    result = CliRunner().invoke(cli, ["--pair", "a", "1", "--pair", "a", "2", "--pair", "a", "1"])
    assert result.output == "(('a', '1'), ('a', '2'))\n"


def test_unique_applies_to_defaults():
    result = _run(True, [], default=("x", "x", "y", "x"))
    assert result.output == "('x', 'y')\n"


def test_unique_applies_to_envvar():
    @click.command()
    @click.option("--tag", multiple=True, unique=True, envvar="FORGE_TAGS")
    def cli(tag):
        click.echo(repr(tag))

    result = CliRunner().invoke(cli, [], env={"FORGE_TAGS": "a b a c"})
    assert result.output == "('a', 'b', 'c')\n"


def test_command_line_overrides_default_then_dedupes():
    result = _run(True, ["--tag", "z", "--tag", "z"], default=("x",))
    assert result.output == "('z',)\n"


def test_error_mode_without_duplicates_passes():
    result = _run("error", ["--tag", "a", "--tag", "b"])
    assert result.exit_code == 0
    assert result.output == "('a', 'b')\n"


def test_error_mode_rejects_duplicates():
    result = _run("error", ["--tag", "a", "--tag", "b", "--tag", "a"])
    assert result.exit_code == 2
    assert "Duplicate value: 'a'." in result.output
    assert "--tag" in result.output


def test_error_mode_reports_first_repeated_value_in_order():
    result = _run("error", ["--tag", "a", "--tag", "b", "--tag", "b", "--tag", "a"])
    assert result.exit_code == 2
    assert "Duplicate value: 'b'." in result.output
    assert "Duplicate value: 'a'." not in result.output


def test_error_mode_uses_converted_value_in_message():
    @click.command()
    @click.option("--n", multiple=True, type=int, unique="error")
    def cli(n):
        click.echo(repr(n))

    result = CliRunner().invoke(cli, ["--n", "3", "--n", "03"])
    assert result.exit_code == 2
    assert "Duplicate value: 3." in result.output


def test_error_mode_applies_to_defaults():
    result = _run("error", [], default=("x", "x"))
    assert result.exit_code == 2
    assert "Duplicate value: 'x'." in result.output


def test_attribute_is_stored():
    assert click.Option(["--t"], multiple=True, unique=True).unique is True
    assert click.Option(["--t"], multiple=True, unique="error").unique == "error"
    assert click.Option(["--t"], multiple=True).unique is False
    assert click.Option(["--t"]).unique is False


@pytest.mark.parametrize("unique", [True, "error"])
def test_requires_multiple(unique):
    with pytest.raises(TypeError, match="'unique' is only valid with 'multiple=True'."):
        click.Option(["--t"], unique=unique)


@pytest.mark.parametrize("unique", ["yes", "first", None, 2.5, ("a",)])
def test_rejects_unknown_values(unique):
    with pytest.raises(TypeError, match="'unique' must be True, False or 'error'."):
        click.Option(["--t"], multiple=True, unique=unique)


def test_unique_false_without_multiple_is_fine():
    assert click.Option(["--t"], unique=False).unique is False


def test_info_dict_unchanged():
    plain = click.Option(["--t"], multiple=True).to_info_dict()
    assert click.Option(["--t"], multiple=True, unique=True).to_info_dict() == plain
    assert "unique" not in plain
