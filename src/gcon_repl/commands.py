"""The REPL's own commands. They start with a colon, which no Icon expression does."""

from __future__ import annotations

import subprocess
from typing import Callable

from .engine import Session

HELP = """\
Type an Icon expression to see every result it produces, or "fails".
Procedures, records, globals, link and $define are kept for the session.

  :help          this list
  :history       the inputs kept so far
  :undo          take back the last input kept
  :reset         forget everything and start again
  :doc name      Gcon's documentation for a function, keyword or topic
  :quit          leave (so does Ctrl-D on an empty line)

Each input is run after replaying the earlier ones, so their side effects
happen again: a file written is written again, read() asks again. :undo
and :reset are the remedy."""


def is_command(text: str) -> bool:
    return text.lstrip().startswith(":")


def run_command(session: Session, line: str, say: Callable[[str], None]) -> bool:
    """Run a colon command, saying its output a line at a time. True means leave."""
    words = line.strip().split(None, 1)
    name = words[0]
    argument = words[1].strip() if len(words) > 1 else ""

    if name in (":quit", ":q"):
        return True
    if name in (":help", ":h", ":?"):
        for text in HELP.split("\n"):
            say(text)
    elif name == ":history":
        if not session.entries:
            say("Nothing yet.")
        for number, entry in enumerate(session.entries, 1):
            label = f"{number}  "
            first, *rest = entry.text.strip("\n").split("\n")
            say(label + first)
            for text in rest:
                say(" " * len(label) + text)
    elif name == ":undo":
        entry = session.undo()
        if entry is None:
            say("Nothing to take back.")
        else:
            say("Took back: " + entry.text.strip().split("\n")[0])
    elif name == ":reset":
        session.reset()
        say("Session cleared.")
    elif name == ":doc":
        if not argument:
            say("Usage: :doc name")
        else:
            try:
                subprocess.run([session.gcon, "doc", "-text", argument])
            except OSError as e:
                say(f"cannot run {session.gcon}: {e.strerror or e}")
    else:
        say(f"Unknown command {name}. :help lists the commands.")
    return False
