# Group options under headings in `--help`

Commands with many options produce one long, flat `Options:` list. Add a `help_group` setting to `click.Option`
so related options can be shown under their own headings.

## API

`click.Option(..., help_group=None)` (and `@click.option(..., help_group=...)`) gets a new keyword argument
`help_group`: a heading string, or `None` (default). The value is stored as the attribute `help_group`.

## Rendering rules for `--help`

The options part of a command's help (this applies to `click.Command` and `click.Group`) is rendered as follows.

1. Options whose `help_group` is `None` or an empty string are **ungrouped**. They stay together in the usual
   `Options:` section, in parameter order. The automatic `--help` option is always ungrouped, so the
   `Options:` section is always the first options section.
2. Each distinct non-empty `help_group` value becomes **its own section**, written after the `Options:` section
   and before any `Commands:` section of a group. The section heading is the `help_group` string used
   verbatim followed by a colon (`help_group="Network"` gives `Network:`), formatted like the `Options:` heading
   (title on its own line, entries indented below it).
3. Sections for groups appear in the order in which each group name is first used by the command's
   parameters; options inside a section keep parameter order. Group names are compared exactly
   (case sensitive).
4. Hidden options (`hidden=True`) are never shown. A group whose options are all hidden is not shown at all.
5. Entries are formatted exactly like entries of the `Options:` section (option names, metavar, help text,
   `show_default`, `envvar` and so on); only their section changes.
6. Arguments are not affected, and commands without any `help_group` render exactly as before.

## Constraints

* The output of `Option.to_info_dict()` must **not** change (do not add a key for `help_group`); existing tests
  check it.
* All existing tests must keep passing and existing behaviour must not change.
