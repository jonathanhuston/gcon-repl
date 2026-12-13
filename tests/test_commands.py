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


# --- :save and :load ------------------------------------------------------------


def quiet(text):
    pass


@needs_gcon
def test_save_writes_a_program_that_does_what_the_session_did(session, tmp_path):
    import subprocess

    session.submit("L := []", quiet)
    session.submit("put(L, 1 to 3)", quiet)
    session.submit("procedure show(x)\n   write(\"size \", *x)\nend", quiet)
    session.submit("show(L)", quiet)
    target = tmp_path / "saved.gcn"
    said, _ = command(session, f":save {target}")
    assert said == [f"Saved to {target}"]
    done = subprocess.run(["gcon", "run", str(target)], capture_output=True, text=True)
    assert done.stdout == "size 3\n"


@needs_gcon
def test_save_adds_the_sessions_suffix_to_a_bare_name(session, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    session.submit("x := 1", quiet)
    command(session, ":save mine")
    assert (tmp_path / "mine.gcn").exists()


@needs_gcon
def test_save_does_not_overwrite_unless_told_to(session, tmp_path):
    session.submit("x := 1", quiet)
    target = tmp_path / "saved.gcn"
    target.write_text("precious")
    said, _ = command(session, f":save {target}")
    assert said == [f"{target} exists: :save! {target} overwrites it."]
    assert target.read_text() == "precious"
    command(session, f":save! {target}")
    assert "procedure main()" in target.read_text()


def test_save_needs_a_file(session):
    assert command(session, ":save")[0] == ["Usage: :save file"]


def test_save_with_nothing_to_save(session, tmp_path):
    said, _ = command(session, f":save {tmp_path / 'x.gcn'}")
    assert said == ["Nothing to save."]
    assert not (tmp_path / "x.gcn").exists()


@needs_gcon
def test_load_brings_in_a_files_procedures(session, tmp_path):
    source = tmp_path / "lib.gcn"
    source.write_text("procedure triple(x)\n   return 3 * x\nend\n\nprocedure main()\nend\n")
    said, _ = command(session, f":load {source}")
    assert said == [f"Loaded {source}: procedure triple.", "Its main was left out."]
    shown = []
    session.submit("triple(14)", shown.append)
    assert shown == ["42\n"]


@needs_gcon
def test_load_reports_errors_by_the_files_lines_and_loads_nothing(session, tmp_path):
    source = tmp_path / "bad.gcn"
    source.write_text("procedure ok()\nend\n\nprocedure bad(\n   return 1\nend\n")
    said, _ = command(session, f":load {source}")
    assert said[0].startswith("line 5: syntax error: ")
    assert session.entries == []


def test_load_of_a_missing_file(session, tmp_path):
    said, _ = command(session, f":load {tmp_path / 'nothing.gcn'}")
    assert said[0].startswith("cannot read ")


def test_load_needs_a_file(session):
    assert command(session, ":load")[0] == ["Usage: :load file"]


@needs_gcon
def test_history_shows_a_loaded_file_by_its_name(session, tmp_path):
    source = tmp_path / "lib.gcn"
    source.write_text("procedure triple(x)\n   return 3 * x\nend\n")
    command(session, f":load {source}")
    assert command(session, ":history")[0] == [f"1  :load {source}"]


def test_help_lists_save_and_load(session):
    text = "\n".join(command(session, ":help")[0])
    assert ":save" in text and ":load" in text
