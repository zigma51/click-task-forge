import click
import pytest
from click.testing import CliRunner


def ask(inputs, **kwargs):
    @click.command()
    def cli():
        click.echo(repr(click.prompt("Number", type=int, **kwargs)))

    return CliRunner().invoke(cli, input=inputs)


def test_default_still_prompts_forever():
    result = ask("a\n" * 12 + "7\n")
    assert result.exit_code == 0
    assert result.output.count("Number: ") == 13
    assert result.output.endswith("7\n")


def test_valid_input_within_limit():
    result = ask("a\nb\n5\n", max_attempts=3)
    assert result.exit_code == 0
    assert result.output.count("Number: ") == 3
    assert result.output.count("Error: ") == 2
    assert result.output.endswith("5\n")


def test_gives_up_after_limit_with_usage_error():
    result = ask("a\nb\nc\n5\n", max_attempts=3)
    assert result.exit_code == 2
    assert result.output.count("Number: ") == 3
    assert "Too many invalid attempts." in result.output
    assert not result.output.rstrip().endswith("5")


def test_error_lines_of_failed_attempts_are_still_printed():
    result = ask("a\nb\n", max_attempts=2)
    assert result.output.count("is not a valid integer") == 2


def test_max_attempts_one():
    assert ask("5\n", max_attempts=1).output.endswith("5\n")
    result = ask("x\n5\n", max_attempts=1)
    assert result.exit_code == 2
    assert result.output.count("Number: ") == 1
    assert "Too many invalid attempts." in result.output


def test_usage_error_type_is_raised_outside_standalone_mode():
    @click.command()
    def cli():
        click.prompt("Number", type=int, max_attempts=2)

    result = CliRunner().invoke(cli, input="a\nb\n", standalone_mode=False)
    assert isinstance(result.exception, click.UsageError)
    assert result.exception.message == "Too many invalid attempts."


def test_blank_input_without_default_is_not_an_attempt():
    result = ask("\n\n5\n", max_attempts=1)
    assert result.exit_code == 0
    assert result.output.count("Number: ") == 3
    assert result.output.endswith("5\n")


def test_default_is_a_valid_attempt():
    result = ask("\n", max_attempts=1, default=7)
    assert result.exit_code == 0
    assert result.output.endswith("7\n")


def test_invalid_default_counts_as_failed_attempt():
    result = ask("\n\n", max_attempts=2, default="oops")
    assert result.exit_code == 2
    assert "Too many invalid attempts." in result.output


def test_confirmation_mismatch_counts_as_failed_attempt():
    @click.command()
    def cli():
        click.echo(click.prompt("Value", confirmation_prompt=True, max_attempts=2))

    result = CliRunner().invoke(cli, input="a\nb\nc\nd\ne\nf\n")
    assert result.exit_code == 2
    assert result.output.count("Value: ") == 2
    assert result.output.count("Repeat for confirmation: ") == 2
    assert "The two entered values do not match." in result.output
    assert "Too many invalid attempts." in result.output


def test_confirmation_success_after_mismatch():
    @click.command()
    def cli():
        click.echo(click.prompt("Value", confirmation_prompt=True, max_attempts=2))

    result = CliRunner().invoke(cli, input="a\nb\nc\nc\n")
    assert result.exit_code == 0
    assert result.output.endswith("c\n")


def test_mixed_conversion_error_and_mismatch():
    @click.command()
    def cli():
        click.echo(click.prompt("N", type=int, confirmation_prompt=True, max_attempts=2))

    result = CliRunner().invoke(cli, input="x\n5\n6\n")
    assert result.exit_code == 2
    assert "Too many invalid attempts." in result.output


@pytest.mark.parametrize("bad", [0, -1, -10])
def test_invalid_max_attempts_raises_before_prompting(bad):
    with pytest.raises(ValueError, match="'max_attempts' must be at least 1."):
        click.prompt("Never shown", max_attempts=bad)


def _option_cli(**kwargs):
    @click.command()
    @click.option("--count", type=int, prompt="Count", **kwargs)
    def cli(count):
        click.echo(repr(count))

    return cli


def test_option_attribute():
    assert click.Option(["--n"], prompt=True, prompt_max_attempts=3).prompt_max_attempts == 3
    assert click.Option(["--n"], prompt=True).prompt_max_attempts is None
    assert click.Option(["--n"]).prompt_max_attempts is None


def test_option_prompts_without_limit_by_default():
    result = CliRunner().invoke(_option_cli(), input="a\n" * 6 + "4\n")
    assert result.exit_code == 0
    assert result.output.endswith("4\n")


def test_option_limit_success():
    result = CliRunner().invoke(_option_cli(prompt_max_attempts=2), input="x\n3\n")
    assert result.exit_code == 0
    assert result.output.count("Count: ") == 2
    assert result.output.endswith("3\n")


def test_option_limit_exceeded():
    result = CliRunner().invoke(_option_cli(prompt_max_attempts=2), input="x\ny\n3\n")
    assert result.exit_code == 2
    assert result.output.count("Count: ") == 2
    assert "Too many invalid attempts." in result.output


def test_option_given_on_command_line_does_not_prompt():
    result = CliRunner().invoke(_option_cli(prompt_max_attempts=1), ["--count", "8"])
    assert result.exit_code == 0
    assert result.output == "8\n"


def test_option_limit_with_callback_validation():
    def positive(ctx, param, value):
        if value <= 0:
            raise click.BadParameter("must be positive")
        return value

    @click.command()
    @click.option("--count", type=int, prompt="Count", callback=positive, prompt_max_attempts=2)
    def cli(count):
        click.echo(repr(count))

    result = CliRunner().invoke(cli, input="0\n-1\n5\n")
    assert result.exit_code == 2
    assert "must be positive" in result.output
    assert "Too many invalid attempts." in result.output


def test_option_declaration_errors():
    with pytest.raises(TypeError, match="'prompt_max_attempts' is only valid with 'prompt'."):
        click.Option(["--n"], prompt_max_attempts=3)
    with pytest.raises(ValueError, match="'prompt_max_attempts' must be at least 1."):
        click.Option(["--n"], prompt=True, prompt_max_attempts=0)


def test_info_dict_unchanged():
    plain = click.Option(["--n"], prompt=True).to_info_dict()
    assert click.Option(["--n"], prompt=True, prompt_max_attempts=3).to_info_dict() == plain
    assert "prompt_max_attempts" not in plain
