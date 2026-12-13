# gcon-repl

An interactive prompt for [Gcon](https://github.com/phonologus/gcon), an implementation of
Icon 9.5. Type an expression and see every result it produces, or that it fails.

```
gcon> s := "banana"
"banana"
gcon> find("an", s)
2
4
gcon> find("an", s) = 10
fails
gcon> s ? { tab(upto('n')); tab(0) }
"nana"
gcon> procedure double(x)
....     return 2 * x
....  end
gcon> double(21)
42
```

It is a Python wrapper around the `gcon` command and changes nothing in Gcon. Input is
coloured as you type, close to what Gcon's VS Code extension shows, and there is multi-line
input, history and completion.

## Install

It needs `gcon` on the `PATH`, Python 3.10 or later, and [uv](https://docs.astral.sh/uv/).
It was written and tested on macOS with Gcon v0.14.2.

```bash
uv tool install git+https://github.com/jonathanhuston/gcon-repl
```

That puts a `gcon-repl` command on the `PATH`. To work on it, or to refresh its list of
built-ins after upgrading Gcon, clone the repository and install from the clone, which runs
the code there as it stands:

```bash
uv tool install --editable .
```

To try a clone without installing, `uv run gcon-repl`.

## Using it

Each result is shown as `image()` gives it. A generator's results are all shown, up to ten,
then a line saying there are more. An expression with no result prints `fails`.

`procedure`, `record`, `global`, `link`, `invocable` and `$define` are kept for the session.
Typing a procedure or record again replaces the earlier one. A variable you assign at the
prompt is local to the REPL's `main`: a procedure sees it only if you declare it `global`.

| Key | |
| --- | --- |
| Enter | run the input, or add a line if a bracket is open or a `procedure` has no `end` yet |
| Alt-Enter | add a line, whatever the input looks like |
| Tab | complete a built-in, a `&keyword`, a reserved word, a name from the session, a command |
| Up, Down, Ctrl-R | history, kept between sessions |
| Ctrl-C | stop the running program, or abandon the input being typed |
| Ctrl-D | leave, on an empty line |

| Command | |
| --- | --- |
| `:help` | the commands |
| `:history` | the inputs kept so far |
| `:undo` | take back the last input kept |
| `:reset` | forget everything and start again |
| `:save file` | write the session as a program that runs by itself (`:save!` overwrites) |
| `:load file` | bring in a source file's procedures, records and globals; its `main` is left out |
| `:doc name` | Gcon's documentation for a function, keyword or topic |
| `:quit` | leave |

| Flag | |
| --- | --- |
| `--icon95` | read the session as strict Icon 9.5 rather than Gcon |
| `--graphics` | allow graphics; off by default, since replay would reopen windows on every line |
| `--gcon PATH` | the `gcon` command to use |
| `--no-color` | no colours; so does setting `NO_COLOR` |
| `--plain` | a plain prompt, with no colours, editing or completion |

## It works by replay

Gcon has no REPL of its own, so each input is run with `gcon run`, as the last step of a
program that first repeats every input kept so far. An input is kept if that program ran to
its end: one that raises a run-time error, calls `stop` or is interrupted is dropped. That
has consequences, which are not going to be fixed:

- **Side effects happen again on every later line.** A file written is written again,
  `read()` asks again, random numbers are drawn again.
- **A slow line stays slow** for the rest of the session.
- **An expression is driven to its last result**, or its eleventh. So `x := 1 to 5` leaves
  `x` at 5, and a reversible assignment `x <- 5` is undone when the REPL asks it for another
  result.
- **A loop prints `fails` when it finishes**, because `every` and `while` produce no result.

`:undo` takes back the last input and `:reset` starts again.

## Colours

The colours are those of the VS Code theme "Dark 2026" for the scopes that Gcon's VS Code
grammar gives each token, so they suit a dark terminal. For another theme, give its file to
the script in a clone:

```bash
uv run python scripts/gen_theme.py path/to/theme.json
```

## After upgrading Gcon

The names of the built-in functions and keywords come from the installed Gcon's catalogue.
Refresh them, in a clone, with:

```bash
uv run python scripts/gen_builtins.py
```

The REPL depends only on `gcon run`, `gcon version` and `gcon env`, and on the shape of
Gcon's error messages. If Gcon gains a REPL of its own, use that instead.

## Tests

```bash
uv run pytest
```

Tests that run `gcon` are skipped where it is not installed.

## Licence

Copyright © 2026 Jonathan Huston.

Distributed under the [MIT licence](LICENSE), as Gcon is. [NOTICE](NOTICE) says which files
are generated from Gcon's catalogue and from a Visual Studio Code theme.
