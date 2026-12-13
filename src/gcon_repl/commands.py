"""The REPL's own commands. They start with a colon, which no Icon expression does."""

from __future__ import annotations

import os
import subprocess
from typing import Callable

from .engine import Session, _title
from .program import saved_program

HELP = """\
Type an Icon expression to see every result it produces, or "fails".
Procedures, records, globals, link and $define are kept for the session.

  :help          this list
  :history       the inputs kept so far
  :undo          take back the last input kept
  :reset         forget everything and start again
  :save file     write the session as a program that runs by itself
  :load file     bring in a source file's procedures, records and globals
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
            first, *rest = (entry.label or entry.text.strip("\n")).split("\n")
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
    elif name in (":save", ":save!"):
        _save(session, argument, name == ":save!", say)
    elif name == ":load":
        _load(session, argument, say)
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


def _save(session: Session, argument: str, overwrite: bool, say: Callable[[str], None]) -> None:
    if not argument:
        say("Usage: :save file")
        return
    if not session.entries:
        say("Nothing to save.")
        return
    path = os.path.expanduser(argument)
    if not os.path.splitext(path)[1]:
        path += os.path.splitext(session.path)[1]  # gcon tells the dialect by the suffix
    if os.path.exists(path) and not overwrite:
        say(f"{path} exists: :save! {path} overwrites it.")
        return
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(saved_program(session.entries, limit=session.limit))
    except OSError as e:
        say(f"cannot write {path}: {e.strerror or e}")
        return
    say(f"Saved to {path}")


def _load(session: Session, argument: str, say: Callable[[str], None]) -> None:
    if not argument:
        say("Usage: :load file")
        return
    path = os.path.expanduser(argument)
    try:
        with open(path, encoding="utf-8") as f:
            source = f.read()
    except (OSError, UnicodeDecodeError) as e:
        say(f"cannot read {path}: {getattr(e, 'strerror', None) or e}")
        return
    entry, skipped = session.entry_from_file(source, argument)
    if entry.empty:
        say(f"Nothing to load in {path}" + (" but its main." if skipped else "."))
        return
    printed: list[str] = []
    outcome = session.submit_entry(entry, printed.append)
    for text in "".join(printed).splitlines():
        say(text)
    for message in outcome.messages:
        say(message)
    if outcome.status == "ok":
        titles = [_title(d) for d in entry.decls]
        what = ", ".join(titles) if 0 < len(titles) <= 6 else f"{len(titles)} declarations"
        say(f"Loaded {path}: {what}.")
        if skipped:
            say("Its main was left out.")
