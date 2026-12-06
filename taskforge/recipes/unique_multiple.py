"""Recipe: `Option(multiple=True, unique=...)`: de-duplicate (or reject duplicates in) repeated option values."""
from __future__ import annotations

from .base import Edit, FeatureSpec, Recipe, Seam

CORE = "src/click/core.py"

SIG_ANCHOR = "        show_envvar: bool = False,\n        deprecated: bool | str = False,\n        **attrs: t.Any,\n    ) -> None:\n"
SIG_NEW = "        show_envvar: bool = False,\n        deprecated: bool | str = False,\n        unique: bool | t.Literal[\"error\"] = False,\n        **attrs: t.Any,\n    ) -> None:\n"
STORE_ANCHOR = "        self.show_envvar = show_envvar\n"
VALIDATE_ANCHOR = "        if self.count:\n            if self.multiple:\n                raise TypeError(\"'count' is not valid with 'multiple'.\")\n"
VALIDATE_NEW = '''        if self.unique not in (False, True, "error"):
            raise TypeError("'unique' must be True, False or 'error'.")
        if self.unique and not self.multiple:
            raise TypeError("'unique' is only valid with 'multiple=True'.")
'''
METHOD_ANCHOR = "    def process_value(self, ctx: Context, value: t.Any) -> t.Any:\n        # process_value has to be overridden on Options in order to capture\n"
METHOD_NEW = '''    def type_cast_value(self, ctx: Context, value: t.Any) -> t.Any:
        """Convert the values, then apply :attr:`unique` to a ``multiple`` option.

        .. versionchanged:: 8.6
            Added the ``unique`` setting.
        """
        value = super().type_cast_value(ctx, value)

        if not self.unique or value is None:
            return value

        seen: list[t.Any] = []

        for item in value:
            if item in seen:
                if self.unique == "error":
                    raise BadParameter(
                        _("Duplicate value: {value!r}.").format(value=item),
                        ctx=ctx,
                        param=self,
                    )

                continue

            seen.append(item)

        return tuple(seen)

'''

INSTRUCTION = """# Add `unique` to multi-value options

An option declared with `multiple=True` collects every occurrence of the option into a tuple. Users often repeat
a value by accident (`--tag a --tag b --tag a`) and commands end up de-duplicating by hand. Add a `unique`
setting to `click.Option` so Click can do this.

## API

`click.Option(..., multiple=True, unique=False)` (and therefore `@click.option(..., unique=...)`) gets a new
keyword argument `unique` that accepts `False` (default, current behaviour), `True`, or the string `"error"`.
The value is stored on the option as the attribute `unique`.

## Behaviour

The setting acts on the final tuple of **converted** values of the option, no matter whether the values came
from the command line, from an environment variable, or from the option's default.

* `unique=False`: unchanged behaviour.
* `unique=True`: remove duplicates. A value is a duplicate if it is equal (`==`) to a value that appears earlier
  in the tuple. The first occurrence is kept and the original order is preserved:
  `--tag a --tag b --tag a` gives `("a", "b")`. Because comparison happens after type conversion, values that
  convert to the same result are duplicates (`type=int` with `--n 1 --n 01` gives `(1,)`; a
  case-insensitive `click.Choice` returns the canonical choice, so `--c A --c a` gives one item). When
  `nargs` is greater than 1 every item is a tuple and whole tuples are compared.
* `unique="error"`: do not remove anything. Instead raise `click.BadParameter` (so the command exits with usage
  error code 2) for the first value, scanning in order, that is equal to a value earlier in the tuple. The
  message is `Duplicate value: {value!r}.` where `{value!r}` is the `repr()` of the converted value, for example
  `Duplicate value: 'a'.`. Scanning `a, b, b, a` reports `'b'`.
* An option with no values (an empty tuple) is returned unchanged.

## Declaration errors

* `unique` set to `True` or `"error"` on an option that is not `multiple=True` raises `TypeError` when the option
  is created; the message is `'unique' is only valid with 'multiple=True'.`.
* Any `unique` value other than `False`, `True` or `"error"` raises `TypeError` when the option is created;
  the message is `'unique' must be True, False or 'error'.`.

## Constraints

* The output of `Option.to_info_dict()` must **not** change (do not add a key for `unique`); existing tests check
  it.
* All existing tests must keep passing and existing behaviour must not change.
"""

TESTS = '''import click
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
    assert result.output == "('a', 'b', 'a')\\n"


def test_unique_removes_duplicates_and_keeps_order():
    result = _run(True, ["--tag", "b", "--tag", "a", "--tag", "b", "--tag", "c", "--tag", "a"])
    assert result.exit_code == 0
    assert result.output == "('b', 'a', 'c')\\n"


def test_unique_no_values():
    assert _run(True, []).output == "()\\n"


def test_unique_single_value():
    assert _run(True, ["--tag", "x"]).output == "('x',)\\n"


def test_unique_compares_converted_values():
    @click.command()
    @click.option("--n", multiple=True, type=int, unique=True)
    def cli(n):
        click.echo(repr(n))

    result = CliRunner().invoke(cli, ["--n", "1", "--n", "01", "--n", "2", "--n", "+2"])
    assert result.output == "(1, 2)\\n"


def test_unique_with_case_insensitive_choice():
    @click.command()
    @click.option("--c", multiple=True, type=click.Choice(["a", "b"], case_sensitive=False), unique=True)
    def cli(c):
        click.echo(repr(c))

    result = CliRunner().invoke(cli, ["--c", "A", "--c", "a", "--c", "B"])
    assert result.output == "('a', 'b')\\n"


def test_unique_with_nargs_compares_whole_tuples():
    @click.command()
    @click.option("--pair", multiple=True, nargs=2, unique=True)
    def cli(pair):
        click.echo(repr(pair))

    result = CliRunner().invoke(cli, ["--pair", "a", "1", "--pair", "a", "2", "--pair", "a", "1"])
    assert result.output == "(('a', '1'), ('a', '2'))\\n"


def test_unique_applies_to_defaults():
    result = _run(True, [], default=("x", "x", "y", "x"))
    assert result.output == "('x', 'y')\\n"


def test_unique_applies_to_envvar():
    @click.command()
    @click.option("--tag", multiple=True, unique=True, envvar="FORGE_TAGS")
    def cli(tag):
        click.echo(repr(tag))

    result = CliRunner().invoke(cli, [], env={"FORGE_TAGS": "a b a c"})
    assert result.output == "('a', 'b', 'c')\\n"


def test_command_line_overrides_default_then_dedupes():
    result = _run(True, ["--tag", "z", "--tag", "z"], default=("x",))
    assert result.output == "('z',)\\n"


def test_error_mode_without_duplicates_passes():
    result = _run("error", ["--tag", "a", "--tag", "b"])
    assert result.exit_code == 0
    assert result.output == "('a', 'b')\\n"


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
'''


class UniqueMultipleRecipe(Recipe):
    name = "unique-multiple"
    subsystem = "parameters"
    seams = [Seam(CORE, "Option.__init__"), Seam(CORE, "Option.process_value"), Seam(CORE, "Parameter.type_cast_value")]

    def build(self, inventory) -> list[FeatureSpec]:
        return [FeatureSpec(
            task_id="unique-multiple-option", title="Option(multiple=True, unique=...)", recipe=self.name,
            subsystem="parameters", behaviours=["value-deduplication", "post-conversion-comparison", "error-mode", "declaration-validation"],
            instruction=INSTRUCTION,
            edits=[Edit(CORE, SIG_ANCHOR, SIG_NEW, "replace"),
                   Edit(CORE, STORE_ANCHOR, "        self.unique = unique\n", "after"),
                   Edit(CORE, VALIDATE_ANCHOR, VALIDATE_NEW, "before"),
                   Edit(CORE, METHOD_ANCHOR, METHOD_NEW, "before")],
            test_source=TESTS, novelty_patterns=[r"\bunique\s*[:=]\s*(bool|False|True)", r"self\.unique\b"],
        )]
