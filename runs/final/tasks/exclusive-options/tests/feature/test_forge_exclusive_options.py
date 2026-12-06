import click
from click.testing import CliRunner


def invoke(command, *args, **kwargs):
    return CliRunner().invoke(command, list(args), standalone_mode=False, **kwargs)


def assert_exclusive_error(result, left="--alpha", right="--beta"):
    assert isinstance(result.exception, click.UsageError)
    assert result.exception.message == (
        f"Options '{left}' and '{right}' are mutually exclusive."
    )


def test_exclusive_with_defaults_to_none():
    option = click.Option(["--alpha"])
    assert option.exclusive_with == ()


def test_explicit_conflict_fails_with_exact_usage_error():
    @click.command()
    @click.option("--alpha", exclusive_with=("beta",))
    @click.option("--beta")
    def command(alpha, beta):
        pass

    assert_exclusive_error(invoke(command, "--alpha", "a", "--beta", "b"))


def test_one_way_declaration_only_conflicts_when_declaring_option_is_supplied():
    @click.command()
    @click.option("--alpha", exclusive_with=("beta",))
    @click.option("--beta")
    def command(alpha, beta):
        pass

    result = invoke(command, "--beta", "b")
    assert result.exception is None


def test_defaults_on_both_options_do_not_conflict():
    @click.command()
    @click.option("--alpha", default="a", exclusive_with=("beta",))
    @click.option("--beta", default="b")
    def command(alpha, beta):
        pass

    result = invoke(command)
    assert result.exception is None


def test_explicit_value_does_not_conflict_with_other_option_default():
    @click.command()
    @click.option("--alpha", exclusive_with=("beta",))
    @click.option("--beta", default="from-default")
    def command(alpha, beta):
        pass

    result = invoke(command, "--alpha", "given")
    assert result.exception is None


def test_environment_values_count_as_supplied():
    @click.command()
    @click.option("--alpha", envvar="ALPHA", exclusive_with=("beta",))
    @click.option("--beta", envvar="BETA")
    def command(alpha, beta):
        pass

    assert_exclusive_error(invoke(command, env={"ALPHA": "a", "BETA": "b"}))


def test_default_map_values_count_as_supplied():
    @click.command()
    @click.option("--alpha", exclusive_with=("beta",))
    @click.option("--beta")
    def command(alpha, beta):
        pass

    result = invoke(command, default_map={"alpha": "a", "beta": "b"})
    assert_exclusive_error(result)


def test_explicit_empty_string_still_counts_as_supplied():
    @click.command()
    @click.option("--alpha", exclusive_with=("beta",))
    @click.option("--beta")
    def command(alpha, beta):
        pass

    assert_exclusive_error(invoke(command, "--alpha", "", "--beta", "b"))


def test_explicit_false_flag_value_still_counts_as_supplied():
    @click.command()
    @click.option("--alpha", is_flag=True, exclusive_with=("beta",))
    @click.option("--beta/--no-beta", default=True)
    def command(alpha, beta):
        pass

    assert_exclusive_error(invoke(command, "--alpha", "--no-beta"))


def test_message_prefers_long_option_spellings():
    @click.command()
    @click.option("-a", "--alpha", exclusive_with=("beta",))
    @click.option("-b", "--beta")
    def command(alpha, beta):
        pass

    assert_exclusive_error(
        invoke(command, "-a", "a", "-b", "b"), "--alpha", "--beta"
    )


def test_message_uses_first_spelling_when_there_is_no_long_spelling():
    @click.command()
    @click.option("-a", "exclusive_with", is_flag=True, exclusive_with=("beta",))
    @click.option("-b", "beta", is_flag=True)
    def command(exclusive_with, beta):
        pass

    assert_exclusive_error(invoke(command, "-a", "-b"), "-a", "-b")


def test_multiple_declared_names_are_checked_in_order():
    @click.command()
    @click.option("--alpha", exclusive_with=("beta", "gamma"))
    @click.option("--beta")
    @click.option("--gamma")
    def command(alpha, beta, gamma):
        pass

    assert_exclusive_error(
        invoke(command, "--alpha", "a", "--beta", "b", "--gamma", "g")
    )


def test_conflicts_are_reported_in_command_parameter_order():
    @click.command()
    @click.option("--alpha", exclusive_with=("beta",))
    @click.option("--beta")
    @click.option("--gamma", exclusive_with=("beta",))
    def command(alpha, beta, gamma):
        pass

    assert_exclusive_error(
        invoke(command, "--alpha", "a", "--beta", "b", "--gamma", "g")
    )


def test_unrelated_explicit_option_is_allowed():
    @click.command()
    @click.option("--alpha", exclusive_with=("beta",))
    @click.option("--beta")
    @click.option("--other")
    def command(alpha, beta, other):
        pass

    result = invoke(command, "--alpha", "a", "--other", "x")
    assert result.exception is None


def test_exclusivity_is_skipped_during_resilient_parsing():
    @click.command()
    @click.option("--alpha", exclusive_with=("beta",))
    @click.option("--beta")
    def command(alpha, beta):
        pass

    result = invoke(command, "--alpha", "a", "--beta", "b", resilient_parsing=True)
    assert result.exception is None
