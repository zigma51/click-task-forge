import click
import pytest
from click.testing import CliRunner


class CommaSeparatedType(click.ParamType):
    name = "comma-separated"

    def convert(self, value, param, ctx):
        return value

    def split_envvar_value(self, rv):
        return rv.split(",") if rv else []


def invoke(command, args=(), **kwargs):
    return CliRunner().invoke(command, args, standalone_mode=False, **kwargs)


def make_command(**option_kwargs):
    @click.command()
    @click.option("--item", envvar="ITEMS", multiple=True, **option_kwargs)
    @click.pass_context
    def command(ctx, item):
        return item, ctx.get_parameter_source("item")

    return command


def test_merges_environment_values_before_command_line_values():
    result = invoke(
        make_command(merge_envvar=True),
        ["--item", "cli-1", "--item", "cli-2"],
        env={"ITEMS": "env-1 env-2"},
    )
    assert result.exit_code == 0
    assert result.return_value == (
        ("env-1", "env-2", "cli-1", "cli-2"),
        click.core.ParameterSource.COMMANDLINE,
    )


def test_merged_values_are_converted_by_the_option_type():
    @click.command()
    @click.option(
        "--number",
        "numbers",
        type=int,
        envvar="NUMBERS",
        multiple=True,
        merge_envvar=True,
    )
    def command(numbers):
        return numbers

    result = invoke(command, ["--number", "3"], env={"NUMBERS": "1 2"})
    assert result.exit_code == 0
    assert result.return_value == (1, 2, 3)


def test_custom_type_environment_splitter_is_used():
    @click.command()
    @click.option(
        "--item",
        envvar="ITEMS",
        multiple=True,
        type=CommaSeparatedType(),
        merge_envvar=True,
    )
    def command(item):
        return item

    result = invoke(command, ["--item", "cli"], env={"ITEMS": "env-1,env-2"})
    assert result.exit_code == 0
    assert result.return_value == ("env-1", "env-2", "cli")


def test_environment_value_alone_keeps_existing_behavior_and_source():
    result = invoke(
        make_command(merge_envvar=True), [], env={"ITEMS": "env-1 env-2"}
    )
    assert result.exit_code == 0
    assert result.return_value == (
        ("env-1", "env-2"),
        click.core.ParameterSource.ENVIRONMENT,
    )


def test_command_line_value_alone_keeps_existing_behavior_and_source():
    result = invoke(make_command(merge_envvar=True), ["--item", "cli"])
    assert result.exit_code == 0
    assert result.return_value == (
        ("cli",),
        click.core.ParameterSource.COMMANDLINE,
    )


def test_merge_is_opt_in_and_default_behavior_replaces_environment_value():
    result = invoke(make_command(), ["--item", "cli"], env={"ITEMS": "env"})
    assert result.exit_code == 0
    assert result.return_value == (
        ("cli",),
        click.core.ParameterSource.COMMANDLINE,
    )


def test_default_map_is_used_when_no_environment_or_command_line_value_exists():
    result = invoke(
        make_command(merge_envvar=True), [], default_map={"item": ["mapped"]}
    )
    assert result.exit_code == 0
    assert result.return_value == (
        ("mapped",),
        click.core.ParameterSource.DEFAULT_MAP,
    )


def test_declared_default_is_used_when_there_are_no_other_values():
    @click.command()
    @click.option("--item", multiple=True, merge_envvar=True, default=("default",))
    @click.pass_context
    def command(ctx, item):
        return item, ctx.get_parameter_source("item")

    result = invoke(command, [])
    assert result.exit_code == 0
    assert result.return_value == (
        ("default",),
        click.core.ParameterSource.DEFAULT,
    )


def test_whitespace_only_environment_value_adds_no_empty_item():
    result = invoke(
        make_command(merge_envvar=True),
        ["--item", "cli"],
        env={"ITEMS": "   "},
    )
    assert result.exit_code == 0
    assert result.return_value == (
        ("cli",),
        click.core.ParameterSource.COMMANDLINE,
    )


def test_whitespace_only_environment_value_without_cli_is_empty_multiple_value():
    result = invoke(make_command(merge_envvar=True), [], env={"ITEMS": "   "})
    assert result.exit_code == 0
    assert result.return_value == (
        (),
        click.core.ParameterSource.ENVIRONMENT,
    )


def test_environment_and_default_map_are_not_merged_without_command_line_value():
    result = invoke(
        make_command(merge_envvar=True),
        [],
        env={"ITEMS": "environment"},
        default_map={"item": ["mapped"]},
    )
    assert result.exit_code == 0
    assert result.return_value == (
        ("environment",),
        click.core.ParameterSource.ENVIRONMENT,
    )


def test_merge_envvar_is_rejected_for_non_multiple_option():
    with pytest.raises(
        ValueError,
        match=r"^merge_envvar is only supported for multiple options\.$",
    ):
        click.Option(["--item"], merge_envvar=True)
