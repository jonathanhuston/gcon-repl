# gcon-repl

An interactive prompt for Gcon (an implementation of Icon 9.5): type an expression, see every
result it produces, or "fails". A Python wrapper around the `gcon` command; it changes nothing
in Gcon. The brief it was built from is `docs/handoff-2026-12-13.md`: read its "Rules for the
work" before changing anything, and its "Stages" for what is still to do.

## State of the work

All four stages of the handoff are done and the command is installed on Jonathan's `PATH`
with `uv tool install --editable .`, so it runs this directory's code as it stands. Of the
handoff's "Open questions for Jonathan", none is left: Jonathan told Gcon's author about it
himself on 13 December 2026. It is published at github.com/jonathanhuston/gcon-repl under the MIT licence, which is
Gcon's; `NOTICE` says which files are generated from other people's work and must be kept up
to date if that changes. The README is also published with GitHub Pages at
<https://jonathanhuston.github.io/gcon-repl/>, built by Jekyll from `main` with the theme in
`_config.yml`; a new top-level file or folder is published too unless that file excludes it. Gcon is the default dialect, with `--icon95` for strict Icon. The colours
follow "Dark 2026", the theme VS Code's saved state named as his on 13 December 2026.

## Commands

```bash
uv run gcon-repl                      # the REPL (add --plain, --icon95, --no-color, --gcon PATH)
uv run pytest                         # all tests; those needing gcon skip where it is absent
uv run python scripts/gen_builtins.py # rewrite src/gcon_repl/builtins.py after a Gcon upgrade
uv run python scripts/gen_theme.py    # rewrite src/gcon_repl/theme.py from a VS Code theme file
```

## How it works

State is kept by replay. For each input, `engine.Session.submit` writes one program to a
temporary file and runs it with `gcon run -nographics`: the declarations so far, then a `main`
that repeats every input kept so far, writes a marker, and evaluates the new input, printing
each result with `image()` (ten at most) or "fails". Output before the marker is thrown away.
An input is kept only if the program reaches its end marker, so one that raises a run-time
error, calls `stop` or is interrupted is dropped (its declarations are kept if it had any).

- `source.py`: tokenizer; `is_complete` (should Enter run it?); `split_input` (declarations
  and expressions).
- `program.py`: builds the program and a map from its lines back to the user's; filters the
  output; parses Gcon's error messages. Runs nothing.
- `engine.py`: `Session`: runs gcon, decides what is kept, words errors in the user's terms.
- `commands.py`: the colon commands. `cli.py`: options, the plain reader, the main loop.
- `highlight.py`: which colour each token gets. `prompt.py`: the `prompt_toolkit` prompt.
- `builtins.py` and `theme.py`: generated; do not edit.

## Things that are not obvious

- An earlier input is replayed as `every { input } \ 11`, not as a bare statement, because the
  first run drove it to its eleventh result. `put(L, 1 to 3)` must put three things on replay
  too.
- A procedure or record typed again replaces the earlier one, and a `$define` an earlier one of
  the same symbol (`program.fold_declarations`). If the new definition makes an earlier input
  fail on replay, the new definition is refused.
- The only things known about Gcon's output are the shapes of its error messages
  (`File F; Line N # message`, and the `Run-time error N` block). They are parsed in
  `program.py` and nowhere else. Gcon changes quickly: if messages stop being recognised, look
  there first.
- The wrapper's own variables in `main` are `gconrepl_n` and `gconrepl_v`. No leading
  underscore: in Gcon that makes a name private to its file.
- Colouring follows the scopes of Gcon's VS Code grammar
  (`editors/vscode/syntaxes/gcon.tmLanguage.json` under the root `gcon env` reports);
  `highlight.SCOPES` maps each kind to its scope. `with` is coloured as a reserved word although
  the grammar leaves it plain. The colours themselves are generated into `theme.py` from a
  VS Code theme file, resolving each scope as VS Code does (most specific rule, then the later).
- `:save` writes an input that gave results as `every input`, and one that failed as a plain
  statement, using the count of results the run reported after its end marker
  (`Entry.results`). That is what makes the saved program do what the session did.
- `:load` submits the file as one input with its `main` removed, so errors are reported by
  the file's own line numbers.
- Tests type into the prompt through `prompt_toolkit`'s pipe input. Completion arrives a moment
  after Tab, so those tests send Enter from a timer.
- You cannot see the terminal. To check the real command, run it in a pseudo-terminal
  (`pty.fork`) with `XDG_STATE_HOME` pointed at a temporary directory, so that Jonathan's
  history file is left alone. A harness that does not answer cursor-position requests makes
  `prompt_toolkit` print a warning; a real terminal does not.

## Rules

- Depend only on `gcon run`, `gcon version` and `gcon env` (`:doc` passes to `gcon doc -text`
  and may fail softly). Do not modify, rebuild or reinstall Gcon; write nothing into its tree.
- One dependency: `prompt_toolkit`. (The handoff allowed Pygments too; nothing uses it.) No
  language-server client, no tree-sitter.
- Tests pass before every commit. Commit messages end with a `Co-Authored-By:` trailer.
- Git on `main`. The GitHub repository is public: pushing and publishing are Jonathan's call
  each time.
- No credentials or home-directory paths in committed files.
- If Gcon gains a REPL of its own, say so and stop.
