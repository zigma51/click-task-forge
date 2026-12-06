from collections import UserDict

import click
from click.testing import CliRunner
import pytest


def _complete(choice, incomplete=""):
    ctx = click.Context(click.Command("cmd"))
    param = click.Option(["--item"], type=choice)
    return choice.shell_complete(ctx, param, incomplete)


def test_choices_without_descriptions_keep_their_completion_values():
    choice = click.Choice(["alpha", "beta"])
    assert [item.value for item in _complete(choice)] == ["alpha", "beta"]


def test_choices_without_descriptions_have_no_help():
    assert [item.help for item in _complete(click.Choice(["alpha"]))] == [None]


def test_descriptions_are_attached_to_the_matching_choice():
    choice = click.Choice(
        ["red", "blue"], descriptions={"red": "Warm color", "blue": "Cool color"}
    )
    items = _complete(choice)
    assert [(item.value, item.help) for item in items] == [
        ("red", "Warm color"),
        ("blue", "Cool color"),
    ]


def test_choices_missing_from_the_description_mapping_have_no_help():
    choice = click.Choice(["red", "blue"], descriptions={"red": "Warm color"})
    items = _complete(choice)
    assert [item.help for item in items] == ["Warm color", None]


def test_prefix_matching_only_returns_matching_descriptions():
    choice = click.Choice(
        ["red", "blue"], descriptions={"red": "Warm color", "blue": "Cool color"}
    )
    items = _complete(choice, "bl")
    assert [(item.value, item.help) for item in items] == [("blue", "Cool color")]


def test_case_insensitive_completion_uses_the_original_choice_for_description_lookup():
    choice = click.Choice(
        ["Alpha", "Beta"],
        case_sensitive=False,
        descriptions={"Alpha": "First", "Beta": "Second"},
    )
    items = _complete(choice, "AL")
    assert len(items) == 1
    assert items[0].help == "First"


def test_descriptions_do_not_change_completion_values_or_order():
    choices = ["Alpha", "beta", "Bravo"]
    without_descriptions = click.Choice(choices, case_sensitive=False)
    with_descriptions = click.Choice(
        choices, case_sensitive=False, descriptions={"Alpha": "A", "Bravo": "B"}
    )
    assert [item.value for item in _complete(with_descriptions, "b")] == [
        item.value for item in _complete(without_descriptions, "b")
    ]


def test_empty_description_is_preserved():
    choice = click.Choice(["red"], descriptions={"red": ""})
    assert _complete(choice)[0].help == ""


def test_mapping_implementations_other_than_dict_are_supported():
    choice = click.Choice(["red"], descriptions=UserDict({"red": "Warm color"}))
    assert _complete(choice)[0].help == "Warm color"


def test_descriptions_must_be_a_mapping_or_none():
    with pytest.raises(TypeError) as exc_info:
        click.Choice(["red"], descriptions=["Warm color"])
    assert str(exc_info.value) == "'descriptions' must be a mapping or None."


def test_conversion_still_returns_the_original_choice_value():
    choice = click.Choice(["Alpha", "Beta"], descriptions={"Alpha": "First"})
    ctx = click.Context(click.Command("cmd"))
    param = click.Option(["--item"], type=choice)
    assert choice.convert("Alpha", param, ctx) == "Alpha"


def test_descriptions_do_not_change_choice_info_dict():
    plain = click.Choice(["red", "blue"])
    described = click.Choice(["red", "blue"], descriptions={"red": "Warm color"})
    assert described.to_info_dict() == plain.to_info_dict()


def test_descriptions_do_not_change_cli_choice_acceptance():
    @click.command()
    @click.option(
        "--color",
        type=click.Choice(["red", "blue"], descriptions={"red": "Warm color"}),
    )
    def cli(color):
        click.echo(color)

    result = CliRunner().invoke(cli, ["--color", "red"])
    assert result.exit_code == 0
    assert result.output == "red\n"


def test_descriptions_do_not_appear_in_cli_help():
    @click.command()
    @click.option(
        "--color",
        type=click.Choice(["red", "blue"], descriptions={"red": "Warm color"}),
    )
    def cli(color):
        pass

    result = CliRunner().invoke(cli, ["--help"])
    assert result.exit_code == 0
    assert "Warm color" not in result.output
