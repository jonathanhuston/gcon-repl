"""The interactive prompt: colours, multi-line input, history and completion."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Callable, Iterable

from prompt_toolkit import PromptSession
from prompt_toolkit.completion import Completer, Completion
from prompt_toolkit.document import Document
from prompt_toolkit.enums import DEFAULT_BUFFER
from prompt_toolkit.filters import has_focus
from prompt_toolkit.history import FileHistory, History, InMemoryHistory
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.lexers import Lexer
from prompt_toolkit.output import ColorDepth
from prompt_toolkit.styles import Style

from .builtins import FUNCTIONS, KEYWORDS
from .commands import is_command
from .highlight import GCON_RESERVED, RESERVED, classify
from .program import Entry
from .source import is_complete, tokenize

PROMPT = "gcon> "
CONTINUATION = "....  "

COMMANDS = {
    ":doc": "Gcon's documentation for a name",
    ":help": "the commands",
    ":history": "the inputs kept so far",
    ":load": "bring in a source file's declarations",
    ":quit": "leave",
    ":reset": "forget everything",
    ":save": "write the session as a program",
    ":undo": "take back the last input",
}

# Colours from the terminal's own palette, so they suit a light or a dark one.
STYLE = {
    "gcon.comment": "ansibrightblack italic",
    "gcon.directive": "ansimagenta",
    "gcon.string": "ansigreen",
    "gcon.cset": "ansigreen",
    "gcon.uset": "ansigreen",
    "gcon.escape": "ansicyan",
    "gcon.number": "ansiyellow",
    "gcon.keyword": "ansimagenta",
    "gcon.control": "ansiblue bold",
    "gcon.word-operator": "ansiblue bold",
    "gcon.declaration": "ansiblue bold",
    "gcon.other-keyword": "ansiblue bold",
    "gcon.modifier": "ansiblue bold",
    "gcon.function-name": "ansiyellow bold",
    "gcon.type-name": "ansiyellow bold",
    "gcon.builtin": "ansicyan",
    "gcon.call": "",
    "gcon.member": "",
    "gcon.variable": "",
    "gcon.assignment": "",
    "gcon.operator": "",
    "gcon.separator": "",
    "prompt": "ansibrightblack",
    "continuation": "ansibrightblack",
}


def history_path(env=os.environ, home: Path | None = None) -> Path:
    """The history file, in the user's state directory."""
    state = env.get("XDG_STATE_HOME")
    base = Path(state) if state else (home or Path.home()) / ".local" / "state"
    return base / "gcon-repl" / "history"


class GconLexer(Lexer):
    def __init__(self, icon95: bool = False):
        self.icon95 = icon95

    def lex_document(self, document):
        text = document.text
        lines: list[list[tuple[str, str]]] = [[]]
        parts = [("", text)] if is_command(text) else classify(text, icon95=self.icon95)
        for kind, part in parts:
            style = f"class:gcon.{kind}" if kind else ""
            for n, piece in enumerate(part.split("\n")):
                if n:
                    lines.append([])
                if piece:
                    lines[-1].append((style, piece))

        def get_line(number: int):
            return lines[number] if number < len(lines) else []

        return get_line


def names_in(entries: Iterable[Entry]) -> list[str]:
    """The names a session has used: its procedures, records, globals and variables."""
    names = set()
    for entry in entries:
        for kind, part in classify(entry.text):
            if kind in ("variable", "call", "function-name", "type-name"):
                names.add(part)
    return sorted(names)


_KEYWORD_PREFIX = re.compile(r"&\w*$")
_WORD_PREFIX = re.compile(r"[A-Za-z_]\w*$")
_COMMAND_PREFIX = re.compile(r"\s*(:\w*)$")


def completion_candidates(
    before: str, names: Iterable[str], *, icon95: bool = False
) -> tuple[str, list[tuple[str, str]]]:
    """What could complete the text before the cursor: (the part typed, [(word, note)])."""
    m = _COMMAND_PREFIX.fullmatch(before)
    if m:
        typed = m.group(1)
        return typed, [(c, note) for c, note in COMMANDS.items() if c.startswith(typed)]
    tokens = tokenize(before)
    if tokens:
        last = tokens[-1]
        if last.kind == "comment" or (last.kind in ("string", "cset", "uset") and not last.closed):
            return "", []
    m = _KEYWORD_PREFIX.search(before)
    if m:
        typed = m.group()
        found = [
            ("&" + name, summary)
            for name, (summary, gcon) in KEYWORDS.items()
            if ("&" + name).startswith(typed) and not (gcon and icon95)
        ]
        return typed, sorted(found)
    m = _WORD_PREFIX.search(before)
    if not m:
        return "", []
    typed = m.group()
    found = {name: "" for name in names if name.startswith(typed)}
    reserved = RESERVED if icon95 else RESERVED | GCON_RESERVED
    found.update((word, "") for word in reserved if word.startswith(typed))
    for name, (signature, _summary, _graphics, gcon) in FUNCTIONS.items():
        if name.startswith(typed) and not (gcon and icon95):
            found[name] = signature
    return typed, sorted(found.items())


class GconCompleter(Completer):
    def __init__(self, names: Callable[[], Iterable[str]], icon95: bool = False):
        self._names = names
        self.icon95 = icon95

    def get_completions(self, document, complete_event):
        typed, found = completion_candidates(
            document.text_before_cursor, self._names(), icon95=self.icon95
        )
        for word, note in found:
            yield Completion(word, start_position=-len(typed), display_meta=note)


def _key_bindings() -> KeyBindings:
    bindings = KeyBindings()
    editing = has_focus(DEFAULT_BUFFER)

    def new_line(buffer) -> None:
        line = buffer.document.current_line_before_cursor
        indent = line[: len(line) - len(line.lstrip())]
        buffer.insert_text("\n" + indent)

    def outdent_end(buffer) -> None:
        """An `end` on a line by itself closes a procedure: put it at the margin."""
        document = buffer.document
        if document.current_line.strip() == "end" and document.current_line != "end":
            start = document.cursor_position + document.get_start_of_line_position()
            finish = document.cursor_position + document.get_end_of_line_position()
            text = document.text[:start] + "end" + document.text[finish:]
            buffer.document = Document(text, start + len("end"))

    @bindings.add("enter", filter=editing)
    def _(event):
        buffer = event.current_buffer
        outdent_end(buffer)
        if is_command(buffer.text) or is_complete(buffer.text):
            buffer.validate_and_handle()
        else:
            new_line(buffer)

    @bindings.add("escape", "enter", filter=editing)
    def _(event):
        new_line(event.current_buffer)

    return bindings


def _continuation(width, line_number, is_soft_wrap):
    if is_soft_wrap:
        return [("", " " * width)]
    return [("class:continuation", CONTINUATION)]


def open_history(path: Path | None = None) -> History:
    path = path or history_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        return FileHistory(str(path))
    except OSError:
        return InMemoryHistory()


class PromptReader:
    """Reads one whole input at a time from the terminal."""

    def __init__(
        self,
        names: Callable[[], Iterable[str]] = lambda: (),
        *,
        icon95: bool = False,
        color: bool = True,
        history: History | None = None,
        input=None,
        output=None,
    ):
        self._session = PromptSession(
            message=[("class:prompt", PROMPT)],
            multiline=True,
            prompt_continuation=_continuation,
            lexer=GconLexer(icon95) if color else None,
            style=Style.from_dict(STYLE) if color else None,
            color_depth=None if color else ColorDepth.DEPTH_1_BIT,
            completer=GconCompleter(names, icon95),
            complete_while_typing=False,
            history=history if history is not None else open_history(),
            key_bindings=_key_bindings(),
            input=input,
            output=output,
        )

    def __call__(self) -> str:
        return self._session.prompt()
