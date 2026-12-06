"""Recipe: limit how often `click.prompt` / prompting options re-ask after invalid input."""
from __future__ import annotations

from .base import Edit, FeatureSpec, Recipe, Seam

CORE = "src/click/core.py"
TERMUI = "src/click/termui.py"

SIG1_ANCHOR = "    err: bool = False,\n    show_choices: bool = True,\n) -> str: ...\n"
SIG1_NEW = "    err: bool = False,\n    show_choices: bool = True,\n    max_attempts: int | None = None,\n) -> str: ...\n"
SIG2_ANCHOR = "    show_choices: bool = True,\n) -> V: ...\n"
SIG2_NEW = "    show_choices: bool = True,\n    max_attempts: int | None = None,\n) -> V: ...\n"
SIG3_ANCHOR = "    show_choices: bool = True,\n) -> V:\n    \"\"\"Prompts a user for input."
SIG3_NEW = "    show_choices: bool = True,\n    max_attempts: int | None = None,\n) -> V:\n    \"\"\"Prompts a user for input."
DOC_ANCHOR = "                         prompt will be \"Group by (day, week): \".\n"
DOC_NEW = ('    :param max_attempts: Give up after this many failed attempts. An attempt\n'
           '        fails when the input cannot be converted or the confirmation does\n'
           '        not match; :exc:`UsageError` is then raised. ``None`` prompts until\n'
           '        the input is valid.\n')
CHECK_ANCHOR = "    if value_proc is None:\n        value_proc = convert_type(type, default)\n\n    prompt = _build_prompt(\n"
CHECK_NEW = '''    if max_attempts is not None and max_attempts < 1:
        raise ValueError("'max_attempts' must be at least 1.")

'''
LOOP_ANCHOR = "    while True:\n        while True:\n            value = prompt_func(prompt)\n"
LOOP_NEW = '''    attempts = 0

    def attempt_failed() -> None:
        nonlocal attempts
        attempts += 1

        if max_attempts is not None and attempts >= max_attempts:
            raise UsageError(_("Too many invalid attempts."))

    while True:
        while True:
            value = prompt_func(prompt)
'''
ERR1_ANCHOR = "            echo(_(\"Error: {message}\").format(message=message), err=err)\n            continue\n"
ERR1_NEW = "            echo(_(\"Error: {message}\").format(message=message), err=err)\n            attempt_failed()\n            continue\n"
ERR2_ANCHOR = "        echo(_(\"Error: The two entered values do not match.\"), err=err)\n"
ERR2_NEW = "        attempt_failed()\n"

OPT_SIG_ANCHOR = "        show_envvar: bool = False,\n        deprecated: bool | str = False,\n        **attrs: t.Any,\n    ) -> None:\n"
OPT_SIG_NEW = "        show_envvar: bool = False,\n        deprecated: bool | str = False,\n        prompt_max_attempts: int | None = None,\n        **attrs: t.Any,\n    ) -> None:\n"
OPT_STORE_ANCHOR = "        self.show_envvar = show_envvar\n"
OPT_STORE_NEW = "        self.prompt_max_attempts = prompt_max_attempts\n"
OPT_VALIDATE_ANCHOR = "        if self.count:\n            if self.multiple:\n                raise TypeError(\"'count' is not valid with 'multiple'.\")\n"
OPT_VALIDATE_NEW = '''        if self.prompt_max_attempts is not None:
            if self.prompt is None:
                raise TypeError("'prompt_max_attempts' is only valid with 'prompt'.")
            if self.prompt_max_attempts < 1:
                raise ValueError("'prompt_max_attempts' must be at least 1.")
'''
OPT_CALL_ANCHOR = "            value_proc=lambda x: self.process_value(ctx, x),\n            **prompt_kwargs,\n        )\n"
OPT_CALL_NEW = "            value_proc=lambda x: self.process_value(ctx, x),\n            max_attempts=self.prompt_max_attempts,\n            **prompt_kwargs,\n        )\n"

INSTRUCTION = """# Limit the number of prompt retries

`click.prompt()` asks again for ever when the typed value is invalid, and so do options declared with
`prompt=True`. In scripts and wizards you often want to give up after a few attempts. Add retry limits.

## API

1. `click.prompt(..., max_attempts=None)` gets a new keyword argument `max_attempts`.
2. `click.Option(..., prompt_max_attempts=None)` (and `@click.option(..., prompt_max_attempts=...)`) gets a
   new keyword argument that is passed to `click.prompt` as `max_attempts` when the option prompts. The value is
   stored as the attribute `prompt_max_attempts`.

`None` (the default) keeps today's behaviour: prompt until the input is valid.

## Behaviour of `click.prompt(max_attempts=N)`

* An **attempt** is one round of "ask for a value, and the confirmation if `confirmation_prompt` is set". An
  attempt **fails** when the value cannot be converted (the usual `Error: ...` line is printed, as today) or
  when the confirmation does not match the value (the usual `Error: The two entered values do not match.` line
  is printed, as today).
* After the Nth failed attempt, no further prompt is shown. Instead `click.UsageError` is raised with the message
  `Too many invalid attempts.` Inside a command run in standalone mode this prints the message and exits with
  code 2.
* A valid attempt returns the value as usual, including when it follows up to `N - 1` failed attempts.
* Blank input when there is no default simply asks again; it is not an attempt. Pressing enter on a prompt that
  has a default accepts the default and is a valid attempt (the default still goes through type conversion as
  today).
* `max_attempts` must be at least 1: `0` or a negative number raises `ValueError` with the message
  `'max_attempts' must be at least 1.` immediately, before anything is printed or read.
* The behaviour of every other argument is unchanged. `EOFError` or `KeyboardInterrupt` still raise `click.Abort`.

## Behaviour of `Option(prompt=..., prompt_max_attempts=N)`

* When the option prompts for its value, the limit above applies to the prompt (failed conversion includes
  everything done by the option's type and callback validation, as already reported through the prompt today).
* Creating an option with `prompt_max_attempts` that is not `None` but without a `prompt` raises `TypeError`
  with the message `'prompt_max_attempts' is only valid with 'prompt'.`
* A `prompt_max_attempts` below 1 raises `ValueError` with the message `'prompt_max_attempts' must be at least 1.`
  when the option is created.

## Constraints

* The output of `Option.to_info_dict()` must **not** change (do not add a key for `prompt_max_attempts`);
  existing tests check it.
* All existing tests must keep passing and existing behaviour must not change.
"""

TESTS = '''import click
import pytest
from click.testing import CliRunner


def ask(inputs, **kwargs):
    @click.command()
    def cli():
        click.echo(repr(click.prompt("Number", type=int, **kwargs)))

    return CliRunner().invoke(cli, input=inputs)


def test_default_still_prompts_forever():
    result = ask("a\\n" * 12 + "7\\n")
    assert result.exit_code == 0
    assert result.output.count("Number: ") == 13
    assert result.output.endswith("7\\n")


def test_valid_input_within_limit():
    result = ask("a\\nb\\n5\\n", max_attempts=3)
    assert result.exit_code == 0
    assert result.output.count("Number: ") == 3
    assert result.output.count("Error: ") == 2
    assert result.output.endswith("5\\n")


def test_gives_up_after_limit_with_usage_error():
    result = ask("a\\nb\\nc\\n5\\n", max_attempts=3)
    assert result.exit_code == 2
    assert result.output.count("Number: ") == 3
    assert "Too many invalid attempts." in result.output
    assert not result.output.rstrip().endswith("5")


def test_error_lines_of_failed_attempts_are_still_printed():
    result = ask("a\\nb\\n", max_attempts=2)
    assert result.output.count("is not a valid integer") == 2


def test_max_attempts_one():
    assert ask("5\\n", max_attempts=1).output.endswith("5\\n")
    result = ask("x\\n5\\n", max_attempts=1)
    assert result.exit_code == 2
    assert result.output.count("Number: ") == 1
    assert "Too many invalid attempts." in result.output


def test_usage_error_type_is_raised_outside_standalone_mode():
    @click.command()
    def cli():
        click.prompt("Number", type=int, max_attempts=2)

    result = CliRunner().invoke(cli, input="a\\nb\\n", standalone_mode=False)
    assert isinstance(result.exception, click.UsageError)
    assert result.exception.message == "Too many invalid attempts."


def test_blank_input_without_default_is_not_an_attempt():
    result = ask("\\n\\n5\\n", max_attempts=1)
    assert result.exit_code == 0
    assert result.output.count("Number: ") == 3
    assert result.output.endswith("5\\n")


def test_default_is_a_valid_attempt():
    result = ask("\\n", max_attempts=1, default=7)
    assert result.exit_code == 0
    assert result.output.endswith("7\\n")


def test_invalid_default_counts_as_failed_attempt():
    result = ask("\\n\\n", max_attempts=2, default="oops")
    assert result.exit_code == 2
    assert "Too many invalid attempts." in result.output


def test_confirmation_mismatch_counts_as_failed_attempt():
    @click.command()
    def cli():
        click.echo(click.prompt("Value", confirmation_prompt=True, max_attempts=2))

    result = CliRunner().invoke(cli, input="a\\nb\\nc\\nd\\ne\\nf\\n")
    assert result.exit_code == 2
    assert result.output.count("Value: ") == 2
    assert result.output.count("Repeat for confirmation: ") == 2
    assert "The two entered values do not match." in result.output
    assert "Too many invalid attempts." in result.output


def test_confirmation_success_after_mismatch():
    @click.command()
    def cli():
        click.echo(click.prompt("Value", confirmation_prompt=True, max_attempts=2))

    result = CliRunner().invoke(cli, input="a\\nb\\nc\\nc\\n")
    assert result.exit_code == 0
    assert result.output.endswith("c\\n")


def test_mixed_conversion_error_and_mismatch():
    @click.command()
    def cli():
        click.echo(click.prompt("N", type=int, confirmation_prompt=True, max_attempts=2))

    result = CliRunner().invoke(cli, input="x\\n5\\n6\\n")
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
    result = CliRunner().invoke(_option_cli(), input="a\\n" * 6 + "4\\n")
    assert result.exit_code == 0
    assert result.output.endswith("4\\n")


def test_option_limit_success():
    result = CliRunner().invoke(_option_cli(prompt_max_attempts=2), input="x\\n3\\n")
    assert result.exit_code == 0
    assert result.output.count("Count: ") == 2
    assert result.output.endswith("3\\n")


def test_option_limit_exceeded():
    result = CliRunner().invoke(_option_cli(prompt_max_attempts=2), input="x\\ny\\n3\\n")
    assert result.exit_code == 2
    assert result.output.count("Count: ") == 2
    assert "Too many invalid attempts." in result.output


def test_option_given_on_command_line_does_not_prompt():
    result = CliRunner().invoke(_option_cli(prompt_max_attempts=1), ["--count", "8"])
    assert result.exit_code == 0
    assert result.output == "8\\n"


def test_option_limit_with_callback_validation():
    def positive(ctx, param, value):
        if value <= 0:
            raise click.BadParameter("must be positive")
        return value

    @click.command()
    @click.option("--count", type=int, prompt="Count", callback=positive, prompt_max_attempts=2)
    def cli(count):
        click.echo(repr(count))

    result = CliRunner().invoke(cli, input="0\\n-1\\n5\\n")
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
'''


class PromptAttemptsRecipe(Recipe):
    name = "prompt-max-attempts"
    subsystem = "prompts"
    seams = [Seam(TERMUI, "prompt"), Seam(CORE, "Option.prompt_for_value")]

    def build(self, inventory) -> list[FeatureSpec]:
        return [FeatureSpec(
            task_id="prompt-max-attempts", title="Prompt retry limit (click.prompt and prompting options)", recipe=self.name,
            subsystem="prompts", behaviours=["interactive-retry-limit", "confirmation-interaction", "error-escalation", "option-prompt-integration"],
            instruction=INSTRUCTION,
            edits=[Edit(TERMUI, SIG1_ANCHOR, SIG1_NEW, "replace"), Edit(TERMUI, SIG2_ANCHOR, SIG2_NEW, "replace"),
                   Edit(TERMUI, SIG3_ANCHOR, SIG3_NEW, "replace"), Edit(TERMUI, DOC_ANCHOR, DOC_NEW, "after"),
                   Edit(TERMUI, CHECK_ANCHOR, CHECK_NEW, "before"), Edit(TERMUI, LOOP_ANCHOR, LOOP_NEW, "replace"),
                   Edit(TERMUI, ERR1_ANCHOR, ERR1_NEW, "replace"), Edit(TERMUI, ERR2_ANCHOR, ERR2_NEW, "after"),
                   Edit(CORE, OPT_SIG_ANCHOR, OPT_SIG_NEW, "replace"), Edit(CORE, OPT_STORE_ANCHOR, OPT_STORE_NEW, "after"),
                   Edit(CORE, OPT_VALIDATE_ANCHOR, OPT_VALIDATE_NEW, "before"), Edit(CORE, OPT_CALL_ANCHOR, OPT_CALL_NEW, "replace")],
            test_source=TESTS, novelty_patterns=[r"max_attempts", r"prompt_max_attempts"], difficulty="hard",
            existing_phrases=["is not a valid integer", "the two entered values do not match", "repeat for confirmation"],
        )]
