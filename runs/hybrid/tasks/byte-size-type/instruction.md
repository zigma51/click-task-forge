# Add a `click.ByteSize` parameter type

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
