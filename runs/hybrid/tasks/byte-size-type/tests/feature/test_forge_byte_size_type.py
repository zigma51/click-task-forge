import click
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
        "1,000KB", "1_000", "1e3", "1KiBB", "1Kib2", "1 KB KB", "\u0661\u0662", "1.5", "1Mi", "1ib",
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
    assert result.output == "1048576\n"


def test_option_value_is_converted():
    result = CliRunner().invoke(_cli(), ["--limit", "2kB"])
    assert result.exit_code == 0
    assert result.output == "2000\n"


def test_option_binary_flag():
    result = CliRunner().invoke(_cli(binary=True), ["--limit", "2K"])
    assert result.output == "2048\n"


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
    assert result.output == "(1000, 2048)\n"


def test_envvar_value():
    @click.command()
    @click.option("--limit", type=click.ByteSize(), envvar="FORGE_LIMIT")
    def cli(limit):
        click.echo(repr(limit))

    result = CliRunner().invoke(cli, [], env={"FORGE_LIMIT": "3MiB"})
    assert result.output == "3145728\n"


def test_argument():
    @click.command()
    @click.argument("size", type=click.ByteSize())
    def cli(size):
        click.echo(repr(size))

    assert CliRunner().invoke(cli, ["4KiB"]).output == "4096\n"


def test_help_metavar():
    result = CliRunner().invoke(_cli(), ["--help"])
    assert "--limit BYTES" in result.output


def test_prompt_converts():
    @click.command()
    @click.option("--limit", type=click.ByteSize(), prompt=True)
    def cli(limit):
        click.echo(repr(limit))

    result = CliRunner().invoke(cli, [], input="2MiB\n")
    assert result.exit_code == 0
    assert result.output.endswith("2097152\n")

    result = CliRunner().invoke(cli, [], input="oops\n1KB\n")
    assert "'oops' is not a valid byte size." in result.output
    assert result.output.endswith("1000\n")
