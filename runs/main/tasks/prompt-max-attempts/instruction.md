# Limit the number of prompt retries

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
