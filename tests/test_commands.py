"""The colon commands. Those that run something need the real gcon."""

import shutil

import pytest

from gcon_repl.commands import is_command, run_command
from gcon_repl.engine import Session

needs_gcon = pytest.mark.skipif(shutil.which("gcon") is None, reason="gcon is not installed")


@pytest.fixture
def session():
    s = Session()
    yield s
    s.close()


def command(session, line):
    said = []
    quit_ = run_command(session, line, said.append)
    return said, quit_


def test_a_line_starting_with_a_colon_is_a_command():
    assert is_command(":help")
    assert is_command("  :undo")
    assert not is_command("x := 1")
    assert not is_command("x[1:2]")


def test_quit_asks_to_leave(session):
    assert command(session, ":quit") == ([], True)
    assert command(session, ":q") == ([], True)


def test_help_lists_every_command(session):
    said, quit_ = command(session, ":help")
    text = "\n".join(said)
    for name in (":help", ":history", ":undo", ":reset", ":doc", ":quit"):
        assert name in text
    assert not quit_


def test_unknown_command_says_so(session):
    said, quit_ = command(session, ":frobnicate now")
    assert said == ["Unknown command :frobnicate. :help lists the commands."]
    assert not quit_


@needs_gcon
def test_history_lists_the_inputs_kept(session):
    session.submit("x := 1", lambda s: None)
    session.submit("procedure f()\n   return x\nend", lambda s: None)
    said, _ = command(session, ":history")
    assert said == ["1  x := 1", "2  procedure f()", "      return x", "   end"]


def test_history_of_a_new_session(session):
    assert command(session, ":history")[0] == ["Nothing yet."]


@needs_gcon
def test_undo_takes_back_the_last_input(session):
    session.submit("x := 1", lambda s: None)
    said, _ = command(session, ":undo")
    assert said == ["Took back: x := 1"]
    assert session.entries == []


def test_undo_with_nothing_to_take_back(session):
    assert command(session, ":undo")[0] == ["Nothing to take back."]


@needs_gcon
def test_reset_clears_the_session(session):
    session.submit("x := 1", lambda s: None)
    said, _ = command(session, ":reset")
    assert said == ["Session cleared."]
    assert session.entries == []


def test_doc_needs_a_name(session):
    assert command(session, ":doc")[0] == ["Usage: :doc name"]
