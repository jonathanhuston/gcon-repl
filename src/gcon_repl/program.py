"""The program the REPL runs for each input, and reading what it prints.

State is kept by replay: every input is run as the last step of a program
that first repeats all the inputs accepted before it.

    <declarations>
    procedure main()
       <earlier inputs>
       <write the begin marker>
       <the new input, each result printed with image()>
       <write the end marker>
    end

Nothing here runs anything: see engine.py.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace

from .source import Item, split_input, tokenize

# The wrapper's own variables in main. No leading underscore: in Gcon that
# marks a name private to its file, and in Icon 9.5 it means nothing.
COUNT = "gconrepl_n"
VALUE = "gconrepl_v"

FAILS = "fails"
MORE = "(more results, not shown)"


@dataclass(frozen=True)
class Expr:
    text: str
    line: int  # the line of the input on which it starts, from 1


@dataclass(frozen=True)
class Entry:
    """One input: its declarations, and the expression to evaluate, if any."""

    text: str
    decls: tuple[Item, ...] = ()
    expr: Expr | None = None
    results: int = 0  # how many results the expression gave when it was run
    label: str | None = None  # what :history shows, where the text would be too long

    @property
    def empty(self) -> bool:
        return not self.decls and self.expr is None

    def without_expr(self) -> "Entry":
        return replace(self, expr=None)


def parse_entry(text: str) -> Entry:
    decls = []
    lines: list[str] = []
    first = None
    for item in split_input(text):
        if item.kind != "expression":
            decls.append(item)
            continue
        if first is None:
            first = item.line
        # Pad with blank lines so the expression's lines keep their numbers.
        lines.extend([""] * (item.line - first - len(lines)))
        lines.extend(item.text.split("\n"))
    expr = Expr("\n".join(lines), first) if first is not None else None
    return Entry(text, tuple(decls), expr)


def _key(decl: Item):
    if decl.kind in ("procedure", "record") and decl.names:
        return ("definition", decl.names[0])
    if decl.kind == "directive" and decl.names:
        return ("define", decl.names[0])
    return None


def fold_declarations(entries: list[Entry]) -> list[tuple[int, Item]]:
    """The declarations in force, each with the index of its entry.

    A procedure or record replaces an earlier one of the same name, and a
    $define an earlier one of the same symbol; the newer takes the later place.
    """
    folded: list[tuple[int, Item]] = []
    for index, entry in enumerate(entries):
        for decl in entry.decls:
            key = _key(decl)
            if key is not None:
                folded = [(i, d) for i, d in folded if _key(d) != key]
            folded.append((index, decl))
    return folded


@dataclass(frozen=True)
class Location:
    """Where a line of the program came from."""

    new: bool  # in the input being run, rather than an earlier one
    entry: int  # index of the entry
    line: int  # line within that input, from 1
    decl: Item | None = None  # the declaration it is in, if it is in one
    closing: bool = False  # the wrapper's line just after the input's last


@dataclass(frozen=True)
class _Span:
    first: int
    last: int
    location: Location  # of the first line


@dataclass(frozen=True)
class Program:
    text: str
    spans: tuple[_Span, ...]

    def locate(self, line: int) -> Location | None:
        for span in self.spans:
            if span.first <= line <= span.last:
                where = span.location
                return replace(where, line=where.line + line - span.first)
            if line == span.last + 1 and span.location.decl is None:
                where = span.location
                return replace(where, line=where.line + span.last - span.first, closing=True)
        return None


def icon_string(s: str) -> str:
    """s as an Icon string literal."""
    out = []
    for c in s:
        if c in '"\\':
            out.append("\\" + c)
        elif 32 <= ord(c) < 127:
            out.append(c)
        else:
            out.append("".join(f"\\x{b:02x}" for b in c.encode("utf-8")))
    return '"' + "".join(out) + '"'


def build_program(
    entries: list[Entry], new: Entry | None, *, begin: str, end: str, limit: int = 10
) -> Program:
    lines: list[str] = []
    spans: list[_Span] = []

    def add(text: str, location: Location) -> None:
        first = len(lines) + 1
        lines.extend(text.split("\n"))
        spans.append(_Span(first, len(lines), location))

    everything = entries + ([new] if new is not None else [])
    new_index = len(entries) if new is not None else -1
    for index, decl in fold_declarations(everything):
        add(decl.text, Location(index == new_index, index, decl.line, decl))

    lines.append("procedure main()")
    for index, entry in enumerate(entries):
        if entry.expr is not None:
            lines.append("   every {")
            add(entry.expr.text, Location(False, index, entry.expr.line))
            lines.append(f"   }} \\ {limit + 1}")
    lines.append(f"   write({icon_string(begin)})")
    if new is not None and new.expr is not None:
        lines.append(f"   {COUNT} := 0")
        lines.append(f"   every {VALUE} := {{")
        add(new.expr.text, Location(True, new_index, new.expr.line))
        lines.append(
            f"   }} do if ({COUNT} +:= 1) > {limit} then {{ write({icon_string(MORE)}); break }}"
            f" else write(image({VALUE}))"
        )
        lines.append(f"   if {COUNT} = 0 then write({icon_string(FAILS)})")
    count = f", {COUNT}" if new is not None and new.expr is not None else ""
    lines.append(f"   write({icon_string(end)}{count})")
    lines.append("end")
    return Program("\n".join(lines) + "\n", tuple(spans))


class OutputFilter:
    """Picks the new input's output out of everything the program prints.

    Output before the begin marker is replay, kept aside in `before`. After
    it, output is passed on as it arrives, up to the end marker. A run-time
    error is held back in `error` so that it can be reported in the user's
    own terms.
    """

    ERROR = b"Run-time error "  # at the start of a line, usually after a blank one

    def __init__(self, begin: bytes, end: bytes):
        self._begin = begin + b"\n"
        self._end = end
        self._pending = b""
        self._line_start = True  # what has been passed on ends at the start of a line
        self.before = b""
        self.error = b""
        self.began = False
        self.finished = False
        self.results = 0  # the count written after the end marker
        self._in_error = False

    def feed(self, data: bytes) -> bytes:
        if self.finished:
            return b""
        if self._in_error:
            self.error += data
            return b""
        if not self.began:
            self.before += data
            at = self.before.find(self._begin)
            if at < 0:
                return b""
            data = self.before[at + len(self._begin) :]
            self.before = self.before[:at]
            self.began = True
        buffer = self._pending + data
        self._pending = b""
        end_at = buffer.find(self._end)
        error_at = self._find_error(buffer)
        if end_at >= 0 and (error_at < 0 or end_at < error_at):
            newline = buffer.find(b"\n", end_at)
            if newline < 0:
                self._pending = buffer[end_at:]  # the count is still to come
            else:
                digits = buffer[end_at + len(self._end) : newline]
                self.results = int(digits) if digits.isdigit() else 0
                self.finished = True
            return self._pass(buffer[:end_at])
        if error_at >= 0:
            self._in_error = True
            self.error = buffer[error_at:]
            shown = buffer[:error_at]
            # Drop the blank line the VM puts before its message.
            if shown.endswith(b"\n") and self._starts_line(shown, len(shown) - 1):
                shown = shown[:-1]
            return self._pass(shown)
        keep = self._held(buffer)
        self._pending = buffer[len(buffer) - keep :]
        return self._pass(buffer[: len(buffer) - keep])

    def _pass(self, shown: bytes) -> bytes:
        if shown:
            self._line_start = shown.endswith(b"\n")
        return shown

    def _starts_line(self, buffer: bytes, at: int) -> bool:
        return self._line_start if at == 0 else buffer[at - 1 : at] == b"\n"

    def _find_error(self, buffer: bytes) -> int:
        at = buffer.find(self.ERROR)
        while at >= 0 and not self._starts_line(buffer, at):
            at = buffer.find(self.ERROR, at + 1)
        return at

    def _held(self, buffer: bytes) -> int:
        """Length of the tail of buffer that may be the start of a marker."""
        for size in range(min(len(buffer), max(len(self._end), len(self.ERROR) + 1)), 0, -1):
            tail = buffer[len(buffer) - size :]
            if size < len(self._end) and self._end.startswith(tail):
                return size
            if self._starts_line(buffer, len(buffer) - size) and (
                self.ERROR.startswith(tail) or (b"\n" + self.ERROR).startswith(tail)
            ):
                return size
        return 0

    def flush(self) -> bytes:
        """At the end of the output: whatever was held back in case it was a marker."""
        pending, self._pending = self._pending, b""
        return b"" if pending.startswith(self._end) else pending


def _saved_input(text: str, results: int, limit: int) -> list[str]:
    tokens = tokenize(text)
    # Indenting a literal that runs over lines could change its value.
    fixed = any(t.kind in ("string", "cset", "uset") and "\n" in t.text for t in tokens)
    # An expression's text never ends in a comment (split_input drops it), so on
    # one line nothing can hide a closing brace.
    one_line = "\n" not in text and not any(t.kind == "op" and t.text == ";" for t in tokens)

    def indented(by: int) -> list[str]:
        return text.split("\n") if fixed else [" " * by + line for line in text.split("\n")]

    cap = f" \\ {limit + 1}" if results > limit else ""
    if results == 0:
        return indented(3)
    if one_line:
        return [f"   every {{ {text} }}{cap}" if cap else f"   every {text}"]
    return ["   every {"] + indented(6) + ["   }" + cap]


def saved_program(entries: list[Entry], *, limit: int = 10) -> str:
    """The session as a program that runs by itself and does what the session did.

    An input that failed is a plain statement, which is the same thing. One
    that gave results is driven with every, as the REPL drove it, and keeps
    the REPL's cap if it reached it.
    """
    lines = [
        "# A gcon-repl session, saved as a program.",
        "# An input that gave results is driven with every, as the REPL ran it.",
        "",
    ]
    for _, decl in fold_declarations(entries):
        lines += [decl.text, ""]
    lines.append("procedure main()")
    for entry in entries:
        if entry.expr is not None:
            lines += _saved_input(entry.expr.text, entry.results, limit)
    lines.append("end")
    return "\n".join(lines) + "\n"


@dataclass(frozen=True)
class RunTimeError:
    number: int
    file: str | None
    line: int | None
    message: str
    details: list[str]
    traceback: list[str]


_RUNTIME = re.compile(r"^Run-time error (\d+)\n(?:File (.*); Line (\d+)\n)?", re.MULTILINE)
_TRANSLATION = re.compile(r"^File (.+); Line (\d+) # (.*)$", re.MULTILINE)


def parse_runtime_error(text: str) -> RunTimeError | None:
    m = _RUNTIME.search(text)
    if not m:
        return None
    rest = text[m.end() :].split("\n")
    while rest and rest[-1] == "":
        rest.pop()
    message = rest[0] if rest else ""
    details: list[str] = []
    traceback: list[str] = []
    into = details
    for line in rest[1:]:
        if line == "Traceback:":
            into = traceback
        else:
            into.append(line)
    return RunTimeError(
        int(m.group(1)),
        m.group(2),
        int(m.group(3)) if m.group(3) else None,
        message,
        details,
        traceback,
    )


def parse_translation_errors(text: str) -> list[tuple[str, int, str]]:
    return [(m.group(1), int(m.group(2)), m.group(3)) for m in _TRANSLATION.finditer(text)]
