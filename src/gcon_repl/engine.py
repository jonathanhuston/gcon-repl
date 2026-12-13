"""A REPL session: runs each input with `gcon run` and keeps what worked."""

from __future__ import annotations

import codecs
import os
import re
import secrets
import signal
import subprocess
import tempfile
from dataclasses import dataclass, field, replace
from typing import Callable

from .program import (
    Entry,
    Location,
    OutputFilter,
    Program,
    RunTimeError,
    build_program,
    parse_entry,
    parse_runtime_error,
    parse_translation_errors,
)

_FROM_LINE = re.compile(r" from line (\d+) in (.*)$")


@dataclass(frozen=True)
class Outcome:
    """What became of an input.

    status: ok, empty, syntax, runtime, ended, interrupted, replay, rejected
    or failed. kept: whether anything of the input joined the session.
    """

    status: str
    kept: bool = False
    messages: list[str] = field(default_factory=list)


class Session:
    def __init__(
        self,
        gcon: str = "gcon",
        *,
        icon95: bool = False,
        graphics: bool = False,
        limit: int = 10,
    ):
        self.gcon = gcon
        self.icon95 = icon95
        self.graphics = graphics
        self.limit = limit
        self.entries: list[Entry] = []
        self._dir = tempfile.TemporaryDirectory(prefix="gcon-repl-")
        self.path = os.path.join(self._dir.name, "session" + (".icn" if icon95 else ".gcn"))
        token = secrets.token_hex(8)
        self._begin = f"\x1egconrepl:{token}:begin"
        self._end = f"\x1egconrepl:{token}:end"

    def close(self) -> None:
        self._dir.cleanup()

    def undo(self) -> Entry | None:
        """Take back the last input that was kept."""
        return self.entries.pop() if self.entries else None

    def reset(self) -> None:
        self.entries.clear()

    def submit(self, text: str, out: Callable[[str], None]) -> Outcome:
        """Run an input, passing what it prints to out as it arrives."""
        return self.submit_entry(parse_entry(text), out)

    def entry_from_file(self, source: str, name: str) -> tuple[Entry, bool]:
        """A source file as an input: its declarations, without its main.

        Also says whether a main was left out: the REPL has its own.
        """
        entry = parse_entry(source)
        decls = tuple(
            d for d in entry.decls if not (d.kind == "procedure" and d.names == ("main",))
        )
        skipped = len(decls) < len(entry.decls)
        return replace(entry, decls=decls, label=f":load {name}"), skipped

    def submit_entry(self, entry: Entry, out: Callable[[str], None]) -> Outcome:
        if entry.empty:
            return Outcome("empty")
        if any(d.kind == "procedure" and d.names == ("main",) for d in entry.decls):
            return Outcome(
                "rejected",
                False,
                ["main is the REPL's own procedure: define others, and call them here."],
            )
        program = build_program(
            self.entries, entry, begin=self._begin, end=self._end, limit=self.limit
        )
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(program.text)

        command = [self.gcon, "run"] + ([] if self.graphics else ["-nographics"]) + [self.path]
        try:
            proc = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        except OSError as e:
            return Outcome("failed", False, [f"cannot run {self.gcon}: {e.strerror or e}"])

        filter_ = OutputFilter(self._begin.encode(), self._end.encode())
        decoder = codecs.getincrementaldecoder("utf-8")("replace")
        line_open = False

        def show(data: bytes, final: bool = False) -> None:
            nonlocal line_open
            shown = decoder.decode(data, final)
            if shown:
                out(shown)
                line_open = not shown.endswith("\n")

        interrupted = False
        try:
            try:
                fd = proc.stdout.fileno()
                while True:
                    data = os.read(fd, 65536)
                    if not data:
                        break
                    show(filter_.feed(data))
                status = proc.wait()
            except KeyboardInterrupt:
                interrupted = True
                status = _stop(proc)
        finally:
            proc.stdout.close()
        show(filter_.flush(), final=True)

        if filter_.finished and not interrupted:
            self.entries.append(replace(entry, results=filter_.results))
            return Outcome("ok", True)

        if line_open:
            out("\n")

        if not filter_.began:
            if interrupted:
                return Outcome("interrupted", False, ["Interrupted."])
            before = filter_.before.decode("utf-8", "replace")
            errors = parse_translation_errors(before)
            if errors:
                return Outcome("syntax", False, self._syntax_messages(errors, program, entry))
            return Outcome("replay", False, self._replay_messages(before, program))

        # The input ran, but not to its end. Its declarations are sound: keep them.
        kept = bool(entry.decls)
        if kept:
            self.entries.append(entry.without_expr())
        if interrupted:
            status_name, messages = "interrupted", ["Interrupted."]
        elif filter_.error:
            error = parse_runtime_error(filter_.error.decode("utf-8", "replace"))
            status_name = "runtime"
            messages = self._runtime_messages(error, program, entry)
        else:
            status_name = "ended"
            messages = [f"The program ended here (exit status {status}): this input is not kept."]
        if kept:
            messages.append("The declarations in this input were kept.")
        return Outcome(status_name, kept, messages)

    # --- reporting, in the user's own terms -----------------------------------

    def _syntax_messages(self, errors, program: Program, entry: Entry) -> list[str]:
        many_lines = "\n" in entry.text.strip()
        messages = []
        for file, line, message in errors:
            if file != self.path:
                messages.append(f"{file}, line {line}: syntax error: {message}")
                continue
            where = program.locate(line)
            if where is None:
                prefix = ""
            elif where.new:
                if where.closing and message.endswith('found "}"'):
                    message = message[: -len('"}"')] + "end of input"
                prefix = f"line {where.line}: " if many_lines else ""
            else:
                prefix = f"in {self._earlier(where)}: "
            messages.append(f"{prefix}syntax error: {message}")
        return messages

    def _earlier(self, where: Location) -> str:
        if where.decl is not None:
            return f"{_title(where.decl)} (input {where.entry + 1}), line {_line_in(where)}"
        return f"input {where.entry + 1}"

    def _runtime_messages(
        self, error: RunTimeError | None, program: Program, entry: Entry | None
    ) -> list[str]:
        if error is None:
            return ["Run-time error."]
        many_lines = entry is not None and "\n" in entry.text.strip()
        messages = [f"Run-time error {error.number}: {error.message}"] + error.details
        with_traceback = False
        if error.file is not None and error.file != self.path:
            messages.append(f"in {error.file}, line {error.line}")
            with_traceback = True
        elif error.line is not None:
            where = program.locate(error.line)
            if where is not None and where.decl is not None:
                messages.append(f"in {_title(where.decl)}, line {_line_in(where)}")
                with_traceback = True
            elif where is not None and where.new and many_lines:
                messages.append(f"at line {where.line}")
        if with_traceback and error.traceback:
            messages.append("Traceback:")
            for line in error.traceback:
                messages.append("   " + self._traceback_line(line, program, many_lines))
        return messages

    def _traceback_line(self, line: str, program: Program, many_lines: bool) -> str:
        m = _FROM_LINE.search(line)
        if not m or m.group(2) != self.path:
            return line
        where = program.locate(int(m.group(1)))
        if where is None:
            origin = "the REPL's own code"
        elif where.decl is not None:
            origin = f"line {_line_in(where)} of {_title(where.decl)}"
        elif where.new:
            origin = f"line {where.line} of the input" if many_lines else "the input"
        else:
            origin = f"input {where.entry + 1}"
        return f"{line[: m.start()]} from {origin}"

    def _replay_messages(self, before: str, program: Program) -> list[str]:
        """The earlier inputs did not run through to the new one."""
        error = parse_runtime_error(before)
        hint = "This input was not kept. :undo takes back the last input; :reset starts again."
        if error is None:
            return ["The earlier inputs ended the program before it reached this one.", hint]
        lines = [error.line] if error.file == self.path and error.line else []
        for line in error.traceback:
            m = _FROM_LINE.search(line)
            if m and m.group(2) == self.path:
                lines.append(int(m.group(1)))
        index = None
        for line in lines:
            where = program.locate(line)
            if where is not None and not where.new and where.decl is None:
                index = where.entry
                break
        if index is None:
            first = "An earlier input no longer runs."
        else:
            summary = self.entries[index].text.strip().split("\n")[0]
            first = f"input {index + 1} no longer runs: {summary}"
        return [first] + self._runtime_messages(error, program, None) + [hint]


def _title(decl) -> str:
    if decl.kind in ("procedure", "record") and decl.names:
        return f"{decl.kind} {decl.names[0]}"
    return decl.text.split("\n")[0]


def _line_in(where: Location) -> int:
    """The line within its declaration, from 1."""
    return where.line - where.decl.line + 1


def _stop(proc: subprocess.Popen) -> int:
    """Stop a program after Ctrl-C. From a terminal it has had the signal too."""
    try:
        if proc.poll() is None:
            proc.send_signal(signal.SIGINT)
        try:
            return proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            proc.kill()
            return proc.wait()
    except KeyboardInterrupt:
        proc.kill()
        return proc.wait()
