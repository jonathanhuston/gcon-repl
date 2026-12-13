"""The engine against the real gcon. Skipped where gcon is not installed."""

import os
import shutil
import signal
import threading

import pytest

from gcon_repl.engine import Session

pytestmark = pytest.mark.skipif(shutil.which("gcon") is None, reason="gcon is not installed")


class Run:
    """A session, with what each input printed."""

    def __init__(self, **options):
        self.session = Session(**options)

    def __call__(self, text):
        shown = []
        outcome = self.session.submit(text, shown.append)
        return "".join(shown), outcome


@pytest.fixture
def run():
    r = Run()
    yield r
    r.session.close()


def test_result_is_printed_as_its_image(run):
    shown, outcome = run('s := "banana"')
    assert shown == '"banana"\n'
    assert outcome.status == "ok" and outcome.kept


def test_variables_carry_over(run):
    run('s := "banana"')
    shown, _ = run("*s")
    assert shown == "6\n"


def test_every_result_of_a_generator_is_printed(run):
    run('s := "banana"')
    shown, _ = run('find("an", s)')
    assert shown == "2\n4\n"


def test_failure_is_said_plainly(run):
    run('s := "banana"')
    shown, outcome = run('find("an", s) = 10')
    assert shown == "fails\n"
    assert outcome.status == "ok" and outcome.kept


def test_results_are_capped():
    r = Run(limit=3)
    try:
        shown, _ = r("1 to 100")
        assert shown == "1\n2\n3\n(more results, not shown)\n"
    finally:
        r.session.close()


def test_output_of_earlier_inputs_is_not_shown_again(run):
    run('write("hello")')
    shown, _ = run("1 + 1")
    assert shown == "2\n"


def test_the_inputs_own_output_comes_before_its_result(run):
    shown, _ = run('write("hello")')
    assert shown == 'hello\n"hello"\n'


def test_procedure_can_be_defined_and_called(run):
    shown, outcome = run("procedure double(x)\n   return 2 * x\nend")
    assert shown == "" and outcome.kept
    shown, _ = run("double(21)")
    assert shown == "42\n"


def test_procedure_can_be_redefined(run):
    run("procedure f()\n   return 1\nend")
    run("procedure f()\n   return 2\nend")
    shown, _ = run("f()")
    assert shown == "2\n"


def test_replay_drives_generators_as_the_first_run_did(run):
    run("L := []")
    run("put(L, 1 to 3)")
    shown, _ = run("*L")
    assert shown == "3\n"


def test_global_makes_a_variable_visible_to_procedures(run):
    run("global total")
    run("procedure add(n)\n   return total +:= n\nend")
    run("total := 10")
    shown, _ = run("add(5)")
    assert shown == "15\n"


def test_syntax_error_is_reported_and_the_input_dropped(run):
    shown, outcome = run("x := (1 + )")
    assert shown == ""
    assert outcome.status == "syntax" and not outcome.kept
    assert outcome.messages == ['syntax error: expected expression, found ")"']
    assert run.session.entries == []


def test_syntax_error_in_a_longer_input_names_the_line(run):
    _, outcome = run("a := 1\nb := (2 + )\nc := 3")
    assert outcome.messages == ['line 2: syntax error: expected expression, found ")"']


def test_input_that_stops_short_is_reported_as_such(run):
    _, outcome = run("x := 1 +")
    assert outcome.messages == ["syntax error: expected expression, found end of input"]


def test_run_time_error_is_reported_and_the_input_dropped(run):
    run('s := "banana"')
    shown, outcome = run("s + 1")
    assert shown == ""
    assert outcome.status == "runtime" and not outcome.kept
    assert outcome.messages == ["Run-time error 102: numeric expected", 'offending value: "banana"']
    shown, _ = run("*s")
    assert shown == "6\n"


def test_output_before_a_run_time_error_is_shown(run):
    shown, outcome = run('write("before") + 1')
    assert shown == "before\n"
    assert outcome.status == "runtime"


def test_run_time_error_in_a_longer_input_names_the_line(run):
    _, outcome = run('a := 1\nb := "x" + a')
    assert outcome.messages[-1] == "at line 2"


def test_run_time_error_inside_a_procedure_says_where(run):
    run("procedure double(x)\n   return 2 * x\nend")
    _, outcome = run('double("a")')
    assert outcome.messages == [
        "Run-time error 102: numeric expected",
        'offending value: "a"',
        "in procedure double, line 2",
        "Traceback:",
        "   main()",
        '   double("a") from the input',
        '   {2 * "a"} from line 2 of procedure double',
    ]


def test_declaration_with_a_syntax_error_is_dropped(run):
    _, outcome = run("procedure f(\n   return 1\nend")
    assert outcome.status == "syntax" and not outcome.kept
    assert outcome.messages[0].startswith("line 2: syntax error: ")
    shown, _ = run("1")
    assert shown == "1\n"


def test_declaration_is_kept_when_the_expression_after_it_fails_to_run(run):
    _, outcome = run('procedure f()\n   return 1\nend\nf() + "a"')
    assert outcome.status == "runtime"
    assert outcome.kept
    shown, _ = run("f()")
    assert shown == "1\n"


def test_stop_ends_the_program_and_the_input_is_dropped(run):
    shown, outcome = run('stop("that is all")')
    assert shown == "that is all\n"
    assert outcome.status == "ended" and not outcome.kept
    shown, _ = run("1")
    assert shown == "1\n"


def test_main_cannot_be_defined(run):
    _, outcome = run("procedure main()\nend")
    assert outcome.status == "rejected" and not outcome.kept


def test_blank_input_does_nothing(run):
    shown, outcome = run("   ")
    assert shown == "" and outcome.status == "empty" and not outcome.kept


def test_undo_takes_back_the_last_input(run):
    run("x := 1")
    run("x := 2")
    assert run.session.undo().text == "x := 2"
    shown, _ = run("x")
    assert shown == "1\n"


def test_undo_brings_back_the_earlier_definition(run):
    run("procedure f()\n   return 1\nend")
    run("procedure f()\n   return 2\nend")
    run.session.undo()
    shown, _ = run("f()")
    assert shown == "1\n"


def test_undo_with_nothing_to_undo(run):
    assert run.session.undo() is None


def test_reset_forgets_everything(run):
    run("x := 1")
    run.session.reset()
    shown, _ = run("x")
    assert shown == "&null\n"


def test_definition_that_breaks_an_earlier_input_is_refused(run):
    run("procedure f()\n   return 1\nend")
    run("f() + 1")
    _, outcome = run('procedure f()\n   return "a"\nend')
    assert outcome.status == "replay" and not outcome.kept
    assert "input 2" in outcome.messages[0]
    shown, _ = run("f()")
    assert shown == "1\n"


def test_icon95_session_reads_strict_icon():
    r = Run(icon95=True)
    try:
        _, outcome = r("x := $'abc'")
        assert outcome.status == "syntax"
        shown, _ = r("with := 3")
        assert shown == "3\n"
    finally:
        r.session.close()


def test_gcon_session_reads_gcon(run):
    shown, outcome = run("*$'abc'")
    assert outcome.status == "ok"
    assert shown == "3\n"


def test_interrupt_stops_the_program_and_not_the_session(run):
    run("x := 5")
    threading.Timer(0.3, os.kill, (os.getpid(), signal.SIGINT)).start()
    shown, outcome = run("every write(1 to 100000000)")
    assert outcome.status == "interrupted" and not outcome.kept
    assert shown.startswith("1\n2\n")
    shown, _ = run("x")
    assert shown == "5\n"


def test_temporary_files_are_removed_on_close():
    session = Session()
    session.submit("1", lambda s: None)
    directory = os.path.dirname(session.path)
    assert os.path.exists(session.path)
    session.close()
    assert not os.path.exists(directory)


def test_missing_gcon_is_reported():
    session = Session(gcon="/no/such/gcon")
    try:
        _, outcome = "", session.submit("1", lambda s: None)
        assert outcome.status == "failed" and not outcome.kept
    finally:
        session.close()


def test_kept_input_remembers_how_many_results_it_gave(run):
    run("L := []")
    run("put(L, 1 to 3)")
    run("*L = 99")
    assert [e.results for e in run.session.entries] == [1, 3, 0]


def test_load_takes_a_files_declarations_and_leaves_its_main(run, tmp_path):
    from gcon_repl.program import parse_entry

    source = "procedure triple(x)\n   return 3 * x\nend\n\nprocedure main()\n   write(triple(2))\nend\n"
    entry, skipped = run.session.entry_from_file(source, "lib.gcn")
    assert skipped
    shown = []
    outcome = run.session.submit_entry(entry, shown.append)
    assert outcome.status == "ok" and shown == []
    shown, _ = run("triple(14)")
    assert shown == "42\n"
    assert run.session.entries[0].label == ":load lib.gcn"
