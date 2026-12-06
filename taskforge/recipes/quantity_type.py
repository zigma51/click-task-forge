"""Recipe family: a new `ParamType` that parses a number-with-unit string into an integer.

Variants are produced from a unit table, so one recipe yields several distinct candidate tasks
(`ByteSize`, `Frequency`).  Each variant has its own rules (unit tables, ambiguity handling, flags).
"""
from __future__ import annotations

from .base import Edit, FeatureSpec, Recipe, Seam

TYPES = "src/click/types.py"
INIT = "src/click/__init__.py"

IMPORT_ANCHOR = "import os\nimport stat\nimport sys\nimport typing as t\nimport uuid\nfrom datetime import datetime\n"
IMPORT_NEW = "import os\nimport re\nimport stat\nimport sys\nimport typing as t\nimport uuid\nfrom datetime import datetime\nfrom fractions import Fraction\n"
CLASS_ANCHOR = "class BoolParamType(ParamType[bool]):"


BYTESIZE_CLASS = '''class ByteSize(ParamType[int, "str | int"]):
    """Converts a human readable size such as ``10MB`` or ``1.5GiB`` to an
    integer number of bytes.

    The value is a non-negative number, optionally followed by a unit (case
    insensitive, optionally separated from the number by whitespace):

    -   ``B`` or no unit: bytes.
    -   ``kB``, ``MB``, ``GB``, ``TB``, ``PB``: powers of 1000.
    -   ``KiB``, ``MiB``, ``GiB``, ``TiB``, ``PiB``: powers of 1024.
    -   ``K``, ``M``, ``G``, ``T``, ``P``: powers of 1000, or powers of 1024
        if ``binary`` is true.

    A value that does not correspond to a whole number of bytes is invalid.

    :param binary: Interpret the single letter units as powers of 1024.

    .. versionadded:: 8.6
    """

    name = "bytes"

    _PATTERN = r"\\s*([0-9]+(?:\\.[0-9]+)?)\\s*([A-Za-z]*)\\s*"
    _EXPONENTS: t.ClassVar[dict[str, int]] = {"": 0, "k": 1, "m": 2, "g": 3, "t": 4, "p": 5}

    def __init__(self, binary: bool = False) -> None:
        self.binary = binary

    def to_info_dict(self) -> dict[str, t.Any]:  # type: ignore[override]
        info_dict: dict[str, t.Any] = dict(super().to_info_dict())
        info_dict["binary"] = self.binary
        return info_dict

    def _factor(self, unit: str) -> int | None:
        unit = unit.lower()
        if unit in ("", "b"):
            return 1
        if len(unit) == 1 and unit in self._EXPONENTS:
            return (1024 if self.binary else 1000) ** self._EXPONENTS[unit]
        if unit.endswith("ib") and unit[:-2] in self._EXPONENTS and len(unit) == 3:
            return 1024 ** self._EXPONENTS[unit[:-2]]
        if unit.endswith("b") and unit[:-1] in self._EXPONENTS and len(unit) == 2:
            return 1000 ** self._EXPONENTS[unit[:-1]]
        return None

    def convert(
        self, value: t.Any, param: Parameter | None, ctx: Context | None
    ) -> int:
        if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
            return value

        if isinstance(value, str):
            import re
            from fractions import Fraction

            match = re.fullmatch(self._PATTERN, value)

            if match is not None:
                factor = self._factor(match.group(2))

                if factor is not None:
                    total = Fraction(match.group(1)) * factor

                    if total.denominator == 1:
                        return int(total)

        self.fail(
            _("{value!r} is not a valid byte size.").format(value=value), param, ctx
        )


'''

FREQUENCY_CLASS = '''class Frequency(ParamType[int, "str | int"]):
    """Converts a frequency such as ``50Hz`` or ``2.4GHz`` to an integer
    number of hertz.

    The value is a non-negative number, optionally followed by a unit (case
    insensitive, optionally separated from the number by whitespace): ``Hz``
    or no unit for hertz, ``kHz``, ``MHz``, ``GHz`` and ``THz`` for powers of
    1000. A value that does not correspond to a whole number of hertz is
    invalid.

    .. versionadded:: 8.6
    """

    name = "frequency"

    _PATTERN = r"\\s*([0-9]+(?:\\.[0-9]+)?)\\s*([A-Za-z]*)\\s*"
    _FACTORS: t.ClassVar[dict[str, int]] = {
        "": 1,
        "hz": 1,
        "khz": 1000,
        "mhz": 1000**2,
        "ghz": 1000**3,
        "thz": 1000**4,
    }

    def convert(
        self, value: t.Any, param: Parameter | None, ctx: Context | None
    ) -> int:
        if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
            return value

        if isinstance(value, str):
            import re
            from fractions import Fraction

            match = re.fullmatch(self._PATTERN, value)

            if match is not None:
                factor = self._FACTORS.get(match.group(2).lower())

                if factor is not None:
                    total = Fraction(match.group(1)) * factor

                    if total.denominator == 1:
                        return int(total)

        self.fail(
            _("{value!r} is not a valid frequency.").format(value=value), param, ctx
        )


'''

BYTESIZE_TESTS = '''import click
import pytest
from click.testing import CliRunner


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("0", 0),
        ("1", 1),
        ("007", 7),
        ("10B", 10),
        ("10b", 10),
        ("1kB", 1000),
        ("1KB", 1000),
        ("1kb", 1000),
        ("2MB", 2_000_000),
        ("3GB", 3 * 10**9),
        ("1TB", 10**12),
        ("1PB", 10**15),
        ("1KiB", 1024),
        ("1kib", 1024),
        ("1MiB", 1024**2),
        ("1GiB", 1024**3),
        ("1TiB", 1024**4),
        ("1PiB", 1024**5),
        ("1.5KiB", 1536),
        ("0.5MB", 500_000),
        ("2.5GB", 2_500_000_000),
        ("1.0B", 1),
        ("1.50KiB", 1536),
        (" 10 MB ", 10_000_000),
        ("10   KiB", 10240),
        ("1k", 1000),
        ("1K", 1000),
        ("1m", 10**6),
        ("1G", 10**9),
        ("1t", 10**12),
    ],
)
def test_convert_strings(text, expected):
    assert click.ByteSize()(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [("1K", 1024), ("1k", 1024), ("2M", 2 * 1024**2), ("1G", 1024**3), ("1T", 1024**4), ("1P", 1024**5),
     ("1KB", 1000), ("1MB", 10**6), ("1KiB", 1024), ("1.5K", 1536), ("10", 10), ("10B", 10)],
)
def test_binary_mode(text, expected):
    assert click.ByteSize(binary=True)(text) == expected


@pytest.mark.parametrize("value", [0, 1, 4096, 10**12])
def test_integers_pass_through(value):
    assert click.ByteSize()(value) == value


def test_none_stays_none():
    assert click.ByteSize()(None) is None


@pytest.mark.parametrize(
    "value",
    [
        "", " ", "abc", "MB", "-1KB", "+1KB", "1.5B", "0.0001KB", "1XB", "1 2 MB", "1.MB", ".5MB",
        "1,000KB", "1_000", "1e3", "1KiBB", "1Kib2", "1 KB KB", "\\u0661\\u0662", "1.5", "1Mi", "1ib",
        -1, -1024, 1.5, 2.0, True, False, [1], (1,), b"1KB",
    ],
)
def test_invalid_values(value):
    with pytest.raises(click.BadParameter) as excinfo:
        click.ByteSize()(value)
    assert f"{value!r} is not a valid byte size." in excinfo.value.message


def test_name_and_info_dict():
    assert click.ByteSize().name == "bytes"
    info = click.ByteSize().to_info_dict()
    assert info["param_type"] == "ByteSize"
    assert info["name"] == "bytes"
    assert info["binary"] is False
    assert click.ByteSize(binary=True).to_info_dict()["binary"] is True


def _cli(**type_kwargs):
    @click.command()
    @click.option("--limit", type=click.ByteSize(**type_kwargs), default="1MiB")
    def cli(limit):
        click.echo(repr(limit))

    return cli


def test_option_default_is_converted():
    result = CliRunner().invoke(_cli(), [])
    assert result.exit_code == 0
    assert result.output == "1048576\\n"


def test_option_value_is_converted():
    result = CliRunner().invoke(_cli(), ["--limit", "2kB"])
    assert result.exit_code == 0
    assert result.output == "2000\\n"


def test_option_binary_flag():
    result = CliRunner().invoke(_cli(binary=True), ["--limit", "2K"])
    assert result.output == "2048\\n"


def test_option_invalid_value_is_a_usage_error():
    result = CliRunner().invoke(_cli(), ["--limit", "abc"])
    assert result.exit_code == 2
    assert "'abc' is not a valid byte size." in result.output
    assert "--limit" in result.output


def test_option_fractional_bytes_rejected():
    result = CliRunner().invoke(_cli(), ["--limit", "1.5B"])
    assert result.exit_code == 2
    assert "'1.5B' is not a valid byte size." in result.output


def test_multiple_values():
    @click.command()
    @click.option("--size", type=click.ByteSize(), multiple=True)
    def cli(size):
        click.echo(repr(size))

    result = CliRunner().invoke(cli, ["--size", "1KB", "--size", "2KiB"])
    assert result.output == "(1000, 2048)\\n"


def test_envvar_value():
    @click.command()
    @click.option("--limit", type=click.ByteSize(), envvar="FORGE_LIMIT")
    def cli(limit):
        click.echo(repr(limit))

    result = CliRunner().invoke(cli, [], env={"FORGE_LIMIT": "3MiB"})
    assert result.output == "3145728\\n"


def test_argument():
    @click.command()
    @click.argument("size", type=click.ByteSize())
    def cli(size):
        click.echo(repr(size))

    assert CliRunner().invoke(cli, ["4KiB"]).output == "4096\\n"


def test_help_metavar():
    result = CliRunner().invoke(_cli(), ["--help"])
    assert "--limit BYTES" in result.output


def test_prompt_converts():
    @click.command()
    @click.option("--limit", type=click.ByteSize(), prompt=True)
    def cli(limit):
        click.echo(repr(limit))

    result = CliRunner().invoke(cli, [], input="2MiB\\n")
    assert result.exit_code == 0
    assert result.output.endswith("2097152\\n")

    result = CliRunner().invoke(cli, [], input="oops\\n1KB\\n")
    assert "'oops' is not a valid byte size." in result.output
    assert result.output.endswith("1000\\n")
'''

FREQUENCY_TESTS = '''import click
import pytest
from click.testing import CliRunner


@pytest.mark.parametrize(
    ("text", "expected"),
    [("0", 0), ("50", 50), ("50Hz", 50), ("50hz", 50), ("2kHz", 2000), ("1.5MHz", 1_500_000),
     ("2.4GHz", 2_400_000_000), ("1THz", 10**12), (" 3 GHz ", 3 * 10**9), ("1KHZ", 1000), ("0.5kHz", 500)],
)
def test_convert_strings(text, expected):
    assert click.Frequency()(text) == expected


@pytest.mark.parametrize(
    "value",
    ["", "abc", "Hz", "-1Hz", "0.5Hz", "1KiB", "1kB", "1 2 Hz", "1e3", "1.5", True, 1.5, -5],
)
def test_invalid_values(value):
    with pytest.raises(click.BadParameter) as excinfo:
        click.Frequency()(value)
    assert f"{value!r} is not a valid frequency." in excinfo.value.message


def test_option_roundtrip():
    @click.command()
    @click.option("--clock", type=click.Frequency(), default="1GHz")
    def cli(clock):
        click.echo(repr(clock))

    assert CliRunner().invoke(cli, []).output == "1000000000\\n"
    assert CliRunner().invoke(cli, ["--clock", "100MHz"]).output == "100000000\\n"
    bad = CliRunner().invoke(cli, ["--clock", "fast"])
    assert bad.exit_code == 2
    assert "'fast' is not a valid frequency." in bad.output
    assert click.Frequency().name == "frequency"
'''

BYTESIZE_INSTRUCTION = """# Add a `click.ByteSize` parameter type

Click has types for integers, floats, paths and dates, but no way to accept a human readable size such as
`10MB` or `1.5GiB` as a command line value. Add a new parameter type, `click.ByteSize`, that converts such
strings to an **integer number of bytes**.

## Public API

* `click.ByteSize(binary: bool = False)` is a `click.ParamType` subclass. It must be importable as
  `click.ByteSize`.
* Its `name` is `"bytes"`, so an option using it shows the metavar `BYTES` in `--help` output
  (for example `--limit BYTES`).
* `to_info_dict()` returns the usual `ParamType` info dictionary plus one extra key, `"binary"`, holding the
  value of the `binary` argument.

## Accepted values

Conversion is done by the usual `ParamType` machinery (calling the type, `Option(type=...)`,
`Argument(type=...)`, defaults, environment variables and prompts all go through it). `None` stays `None`.

1. **Integers.** A non-negative `int` is returned unchanged. `bool` values are *not* accepted. Negative
   integers are invalid. Floats and every other non-string type are invalid.
2. **Strings.** After removing leading and trailing whitespace, a string must consist of a non-negative decimal
   number, optional whitespace, and an optional unit. The number is one or more ASCII digits `0-9`,
   optionally followed by `.` and one or more ASCII digits. There is no sign, no exponent, no thousands
   separator, and no leading `.`. Units are case insensitive:
   * no unit or `B`: bytes (factor 1)
   * `kB`, `MB`, `GB`, `TB`, `PB`: powers of 1000
   * `KiB`, `MiB`, `GiB`, `TiB`, `PiB`: powers of 1024
   * `K`, `M`, `G`, `T`, `P`: powers of **1000** by default, powers of **1024** when `binary=True`
     (the two-letter `kB`/`MB`/... and `KiB`/`MiB`/... units are unaffected by `binary`)
3. The result is `number x factor` computed **exactly** (no floating point rounding). If it is not a whole
   number of bytes (for example `1.5B` or `0.0001KB`) the value is invalid; `1.5KiB` is 1536 and `1.0B` is 1.

## Errors

An invalid value raises `click.BadParameter` through the normal `ParamType.fail` mechanism, with the message
`{value!r} is not a valid byte size.` where `{value!r}` is the `repr()` of the offending value, for example
`'abc' is not a valid byte size.`. On the command line this therefore produces exit code 2 and
`Invalid value for '--limit': 'abc' is not a valid byte size.`.

## Constraints

* All existing tests must keep passing. Do not change any existing behaviour.
* Do not add third party dependencies.
"""

FREQUENCY_INSTRUCTION = """# Add a `click.Frequency` parameter type

Add a new parameter type, `click.Frequency`, that converts a frequency string such as `50Hz` or `2.4GHz` to an
**integer number of hertz**.

## Public API

* `click.Frequency()` is a `click.ParamType` subclass importable as `click.Frequency`; its `name` is
  `"frequency"`.

## Accepted values

1. A non-negative `int` is returned unchanged; `bool`, negative integers, floats and other non-string types are
   invalid. `None` stays `None`.
2. After removing leading and trailing whitespace, a string is a non-negative decimal number (ASCII digits,
   optionally `.` followed by digits; no sign or exponent), optional whitespace, and an optional unit. Units are
   case insensitive: none or `Hz` (factor 1), `kHz` (1000), `MHz` (1000^2), `GHz` (1000^3), `THz` (1000^4).
   Binary units such as `KiB` are not accepted.
3. The result is `number x factor` computed exactly; if it is not a whole number of hertz (for example `0.5Hz`)
   the value is invalid.

## Errors

An invalid value raises `click.BadParameter` through `ParamType.fail` with the message
`{value!r} is not a valid frequency.`.

## Constraints

* All existing tests must keep passing; do not add third party dependencies.
"""


class QuantityTypeRecipe(Recipe):
    name = "quantity-type"
    subsystem = "types"
    seams = [Seam(TYPES, "BoolParamType"), Seam(TYPES, "ParamType.fail"), Seam(TYPES, "Choice")]

    def _edits(self, cls_text: str, exported: str) -> list[Edit]:
        return [
            Edit(TYPES, CLASS_ANCHOR, cls_text, "before"),
            Edit(INIT, "from .types import Choice as Choice\n", f"from .types import {exported} as {exported}\n", "before"),
        ]

    def build(self, inventory) -> list[FeatureSpec]:
        return [
            FeatureSpec(
                task_id="byte-size-type", title="ByteSize parameter type", recipe=self.name,
                subsystem="types", behaviours=["unit-parsing", "exact-arithmetic", "type-validation", "binary-flag"],
                instruction=BYTESIZE_INSTRUCTION, edits=self._edits(BYTESIZE_CLASS, "ByteSize"),
                test_source=BYTESIZE_TESTS,
                novelty_patterns=[r"\bByteSize\b"], params={"type": "ByteSize"},
            ),
            FeatureSpec(
                task_id="frequency-type", title="Frequency parameter type", recipe=self.name,
                subsystem="types", behaviours=["unit-parsing", "exact-arithmetic", "type-validation"],
                instruction=FREQUENCY_INSTRUCTION, edits=self._edits(FREQUENCY_CLASS, "Frequency"),
                test_source=FREQUENCY_TESTS, novelty_patterns=[r"\bFrequency\b"], difficulty="easy",
                params={"type": "Frequency"},
            ),
        ]
