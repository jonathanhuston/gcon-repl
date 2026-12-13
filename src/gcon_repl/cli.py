"""The gcon-repl command."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from typing import Callable

from . import __version__
from .commands import is_command, run_command
from .engine import Session
from .source import is_complete

PROMPT = "gcon> "
CONTINUATION = "....  "


class PlainReader:
    """Reads an input a line at a time with input(), or a stand-in for it."""

    def __init__(self, read_line: Callable[[str], str] = input):
        self._read_line = read_line

    def __call__(self) -> str:
        text = self._read_line(PROMPT)
        while not is_command(text) and not is_complete(text):
            text += "\n" + self._read_line(CONTINUATION)
        return text


def loop(session: Session, read_input: Callable[[], str], write: Callable[[str], None]) -> None:
    """Read inputs and run them until :quit or the end of the input."""
    while True:
        try:
            text = read_input()
        except EOFError:
            return
        except KeyboardInterrupt:
            continue
        if not text.strip():
            continue
        if is_command(text):
            if run_command(session, text, lambda line: write(line + "\n")):
                return
            continue
        outcome = session.submit(text, write)
        for message in outcome.messages:
            write(message + "\n")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gcon-repl",
        description="An interactive prompt for Gcon: type an Icon expression, see its results.",
    )
    parser.add_argument(
        "--icon95", action="store_true", help="read the session as strict Icon 9.5, not Gcon"
    )
    parser.add_argument(
        "--graphics",
        action="store_true",
        help="allow graphics (off by default: replay would reopen windows on every line)",
    )
    parser.add_argument("--gcon", default="gcon", metavar="PATH", help="the gcon command to use")
    parser.add_argument("--no-color", action="store_true", help="no colours")
    parser.add_argument(
        "--plain", action="store_true", help="a plain prompt: no colours, editing or completion"
    )
    parser.add_argument("--version", action="version", version=f"gcon-repl {__version__}")
    return parser


def gcon_version(gcon: str) -> str | None:
    """What `gcon version` says, or None if gcon cannot be run."""
    try:
        done = subprocess.run([gcon, "version"], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.strip() if done.returncode == 0 else None


def wants_color(options: argparse.Namespace, env=os.environ) -> bool:
    """Colour unless --no-color was given or NO_COLOR is set (https://no-color.org)."""
    return not options.no_color and not env.get("NO_COLOR")


def _write(text: str) -> None:
    sys.stdout.write(text)
    sys.stdout.flush()


def _input(prompt: str) -> str:
    try:
        return input(prompt)
    except (KeyboardInterrupt, EOFError):
        print()  # leave the prompt's line
        raise


def main(argv: list[str] | None = None) -> int:
    options = build_parser().parse_args(argv)
    version = gcon_version(options.gcon)
    if version is None:
        print(f"gcon-repl: cannot run {options.gcon!r}: is Gcon installed?", file=sys.stderr)
        return 2
    interactive = sys.stdin.isatty() and sys.stdout.isatty()
    session = Session(options.gcon, icon95=options.icon95, graphics=options.graphics)
    try:
        if interactive:
            dialect = "Icon 9.5" if options.icon95 else "Gcon"
            print(f"gcon-repl {__version__} on {version}, reading {dialect}. :help for help.")
            if options.plain:
                reader = PlainReader(_input)
            else:
                from .prompt import PromptReader, names_in

                reader = PromptReader(
                    lambda: names_in(session.entries),
                    icon95=options.icon95,
                    color=wants_color(options),
                )
        else:
            reader = PlainReader(lambda prompt: input())
        loop(session, reader, _write)
    finally:
        session.close()
    return 0
