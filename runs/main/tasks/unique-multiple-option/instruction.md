# Add `unique` to multi-value options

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
