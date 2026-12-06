import enum

import click
from click.testing import CliRunner


def make_option(choice, *, multiple=True):
    return click.Option(["--item"], type=choice, multiple=multiple)


def complete(choice, param, selected="__missing__", incomplete="", token_normalize_func=None):
    params = {} if selected == "__missing__" else {param.name: selected}
    command = click.Command("cmd", params=[param])
    ctx = click.Context(
        command,
        token_normalize_func=token_normalize_func,
    )
    ctx.params.update(params)
    return [item.value for item in choice.shell_complete(ctx, param, incomplete)]


def test_default_does_not_exclude_selected_values():
    choice = click.Choice(["red", "blue"])
    param = make_option(choice)

    assert choice.exclude_selected is False
    assert complete(choice, param, ("red",)) == ["red", "blue"]


def test_opt_in_excludes_selected_value_from_multiple_option():
    choice = click.Choice(["red", "blue", "green"], exclude_selected=True)
    param = make_option(choice)

    assert complete(choice, param, ("blue",)) == ["red", "green"]


def test_opt_in_excludes_all_selected_values():
    choice = click.Choice(["red", "blue", "green"], exclude_selected=True)
    param = make_option(choice)

    assert complete(choice, param, ("red", "green")) == ["blue"]


def test_repeated_values_remain_suggested_by_default():
    choice = click.Choice(["red", "blue"])
    param = make_option(choice)

    assert complete(choice, param, ("red", "red")) == ["red", "blue"]


def test_single_option_does_not_filter_selected_value():
    choice = click.Choice(["red", "blue"], exclude_selected=True)
    param = make_option(choice, multiple=False)

    assert complete(choice, param, "red") == ["red", "blue"]


def test_no_existing_value_does_not_filter_choices():
    choice = click.Choice(["red", "blue"], exclude_selected=True)
    param = make_option(choice)

    assert complete(choice, param) == ["red", "blue"]


def test_none_existing_value_does_not_filter_choices():
    choice = click.Choice(["red", "blue"], exclude_selected=True)
    param = make_option(choice)

    assert complete(choice, param, None) == ["red", "blue"]


def test_scalar_existing_value_is_treated_as_one_selection():
    choice = click.Choice(["red", "blue"], exclude_selected=True)
    param = make_option(choice)

    assert complete(choice, param, "red") == ["blue"]


def test_case_insensitive_selected_value_is_excluded():
    choice = click.Choice(["Red", "Blue"], case_sensitive=False, exclude_selected=True)
    param = make_option(choice)

    assert complete(choice, param, ("rED",)) == ["blue"]


def test_context_token_normalization_is_used_for_selected_values():
    choice = click.Choice(["Alpha", "Beta"], exclude_selected=True)
    param = make_option(choice)

    assert complete(
        choice,
        param,
        ("ALPHA",),
        token_normalize_func=str.lower,
    ) == ["beta"]


def test_incomplete_prefix_is_applied_after_excluding_selected_values():
    choice = click.Choice(["red", "rose", "blue"], exclude_selected=True)
    param = make_option(choice)

    assert complete(choice, param, ("red",), "r") == ["rose"]


def test_unselected_order_and_duplicate_suggestions_are_preserved():
    choice = click.Choice(["red", "red", "blue"], exclude_selected=True)
    param = make_option(choice)

    assert complete(choice, param) == ["red", "red", "blue"]
    assert complete(choice, param, ("blue",)) == ["red", "red"]
    assert complete(choice, param, ("red",)) == ["blue"]


def test_unknown_selected_value_does_not_suppress_choices():
    choice = click.Choice(["red", "blue"], exclude_selected=True)
    param = make_option(choice)

    assert complete(choice, param, ("other",)) == ["red", "blue"]


def test_enum_selected_value_is_excluded():
    class Color(enum.Enum):
        RED = "red"
        BLUE = "blue"

    choice = click.Choice(Color, exclude_selected=True)
    param = make_option(choice)

    assert complete(choice, param, (Color.RED,)) == ["BLUE"]


def test_exclude_selected_does_not_change_info_dict():
    ordinary = click.Choice(["red", "blue"])
    configured = click.Choice(["red", "blue"], exclude_selected=True)

    assert configured.to_info_dict() == ordinary.to_info_dict()


def test_repeated_option_values_still_parse_normally_with_cli_runner():
    choice = click.Choice(["red", "blue"], exclude_selected=True)

    @click.command()
    @click.option("--item", type=choice, multiple=True)
    def cli(item):
        click.echo("|".join(item))

    result = CliRunner().invoke(cli, ["--item", "red", "--item", "red"])

    assert result.exit_code == 0
    assert result.output == "red|red\n"
