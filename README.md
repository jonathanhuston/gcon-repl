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
gcon> procedure double(x)
....     return 2 * x
....  end
gcon> double(21)
42
```

It needs `gcon` on the `PATH` and [uv](https://docs.astral.sh/uv/). From this directory:

```bash
uv run gcon-repl
```

`:help` lists the commands. Enter runs an input once its brackets are closed and any
`procedure` has its `end`; Alt-Enter always adds a line. Ctrl-C stops a running program,
Ctrl-D on an empty line leaves.

## It works by replay

Each input is run as the last step of a program that first repeats every input kept so far.
That has consequences:

- Side effects happen again on every later line: a file written is written again, `read()`
  asks again, random numbers are drawn again.
- A slow line stays slow for the rest of the session.
- An expression is driven to its last result (or its eleventh), so `x := 1 to 5` leaves `x`
  at 5, and a reversible assignment `x <- 5` is undone.

`:undo` takes back the last input and `:reset` starts again.

This is a work in progress: see `docs/handoff-2026-12-13.md`.
