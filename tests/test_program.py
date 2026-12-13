from gcon_repl.program import (
    OutputFilter,
    build_program,
    fold_declarations,
    parse_entry,
    parse_runtime_error,
    parse_translation_errors,
)

BEGIN = "<<begin>>"
END = "<<end>>"


def build(history, new=None, limit=10):
    return build_program(
        [parse_entry(t) for t in history],
        parse_entry(new) if new is not None else None,
        begin=BEGIN,
        end=END,
        limit=limit,
    )


def line_of(program, needle):
    for number, line in enumerate(program.text.split("\n"), 1):
        if needle in line:
            return number
    raise AssertionError(f"{needle!r} not in program")


# --- parse_entry --------------------------------------------------------------


def test_entry_separates_declarations_from_the_expression():
    entry = parse_entry("procedure f()\n   return 1\nend\nf() + 1")
    assert [d.kind for d in entry.decls] == ["procedure"]
    assert entry.expr.text == "f() + 1"
    assert entry.expr.line == 4


def test_entry_joins_expressions_keeping_their_lines():
    entry = parse_entry("a := 1\nglobal g\nc := 3")
    assert entry.expr.text == "a := 1\n\nc := 3"
    assert entry.expr.line == 1


def test_entry_with_nothing_in_it_is_empty():
    assert parse_entry("  # note").empty


# --- fold_declarations --------------------------------------------------------


def test_later_procedure_replaces_an_earlier_one_of_the_same_name():
    entries = [
        parse_entry("procedure f()\n   return 1\nend"),
        parse_entry("global g"),
        parse_entry("procedure f()\n   return 2\nend"),
    ]
    folded = fold_declarations(entries)
    assert [(d.kind, d.names) for _, d in folded] == [("global", ("g",)), ("procedure", ("f",))]
    assert "return 2" in folded[1][1].text
    assert folded[1][0] == 2  # the index of the entry it came from


def test_record_replaces_a_procedure_of_the_same_name():
    entries = [parse_entry("procedure p()\nend"), parse_entry("record p(a)")]
    assert [d.kind for _, d in fold_declarations(entries)] == ["record"]


def test_define_replaces_an_earlier_define_of_the_same_symbol():
    entries = [parse_entry("$define N 3"), parse_entry("$define N 4")]
    assert [d.text for _, d in fold_declarations(entries)] == ["$define N 4"]


# --- build_program ------------------------------------------------------------


def test_program_puts_declarations_before_main():
    program = build(["procedure f()\n   return 1\nend"], "f()")
    assert line_of(program, "procedure f()") < line_of(program, "procedure main()")
    assert program.text.rstrip().endswith("end")


def test_history_is_replayed_before_the_marker_and_the_new_input_after():
    program = build(['s := "banana"'], 'find("an", s)')
    assert (
        line_of(program, 's := "banana"')
        < line_of(program, BEGIN)
        < line_of(program, 'find("an", s)')
        < line_of(program, END)
    )


def test_new_input_lines_map_back_to_the_input():
    program = build(["x := 1"], "a := 1\nb := a +\n   2")
    where = program.locate(line_of(program, "   2"))
    assert where.new and where.line == 3 and where.decl is None


def test_history_lines_map_back_to_their_entry():
    program = build(["x := 1", "y := 2"], "x + y")
    where = program.locate(line_of(program, "y := 2"))
    assert not where.new and where.entry == 1 and where.line == 1


def test_declaration_lines_map_back_to_the_declaration():
    program = build(["procedure f(x)\n   return x * 2\nend"], "f(1)")
    where = program.locate(line_of(program, "return x * 2"))
    assert where.entry == 0 and where.line == 2
    assert where.decl.names == ("f",)


def test_declaration_in_the_new_input_maps_to_the_input():
    program = build([], "x := 1\nprocedure f()\n   return 2\nend")
    where = program.locate(line_of(program, "return 2"))
    assert where.new and where.line == 3 and where.decl.names == ("f",)


def test_the_line_closing_the_new_input_counts_as_its_last_line():
    program = build([], "x := 1 +")
    where = program.locate(line_of(program, "x := 1 +") + 1)
    assert where.new and where.line == 1 and where.closing


def test_declaration_only_input_has_both_markers_and_no_results():
    program = build([], "global g")
    assert line_of(program, BEGIN) < line_of(program, END)
    assert "fails" not in program.text


# --- OutputFilter -------------------------------------------------------------


def feed_all(chunks):
    f = OutputFilter(BEGIN.encode(), END.encode())
    shown = b"".join(f.feed(c) for c in chunks)
    return f, shown


def test_filter_discards_what_comes_before_the_marker():
    f, shown = feed_all([b"old output\n<<begin>>\nnew\n<<end>>\n"])
    assert shown == b"new\n"
    assert f.began and f.finished


def test_filter_finds_markers_split_across_chunks():
    f, shown = feed_all([b"old\n<<be", b"gin>>\nne", b"w\n<<en", b"d>>\n"])
    assert shown == b"new\n"
    assert f.finished


def test_filter_shows_output_as_it_arrives():
    f = OutputFilter(BEGIN.encode(), END.encode())
    f.feed(b"<<begin>>\n")
    assert f.feed(b"name? ") == b"name? "


def test_filter_keeps_the_replay_output_when_the_marker_never_comes():
    f, shown = feed_all([b"File x.gcn; Line 2 # oops\n"])
    assert shown == b""
    assert not f.began
    assert f.before == b"File x.gcn; Line 2 # oops\n"


def test_filter_holds_back_a_run_time_error():
    f, shown = feed_all(
        [b"<<begin>>\nbefore\n", b"\nRun-time error 102\nFile x.gcn; Line 4\nnumeric expected\n"]
    )
    assert shown == b"before\n"
    assert not f.finished
    assert f.error == b"Run-time error 102\nFile x.gcn; Line 4\nnumeric expected\n"


def test_filter_shows_a_held_back_tail_that_was_not_a_marker():
    f = OutputFilter(BEGIN.encode(), END.encode())
    f.feed(b"<<begin>>\n")
    assert f.feed(b"a <<en") == b"a "
    assert f.feed(b"ough\n") == b"<<enough\n"


def test_filter_flush_gives_back_what_it_was_holding():
    f = OutputFilter(BEGIN.encode(), END.encode())
    f.feed(b"<<begin>>\nabc\n<<e")
    assert f.flush() == b"<<e"


# --- error parsing ------------------------------------------------------------

RUNTIME = """Run-time error 102
File /tmp/s/session.gcn; Line 7
numeric expected
offending value: "q"
Traceback:
main()
f(2) from line 13 in /tmp/s/session.gcn
{2 * "q"} from line 7 in /tmp/s/session.gcn
"""


def test_parse_runtime_error():
    err = parse_runtime_error(RUNTIME)
    assert err.number == 102
    assert err.file == "/tmp/s/session.gcn"
    assert err.line == 7
    assert err.message == "numeric expected"
    assert err.details == ['offending value: "q"']
    assert err.traceback == [
        "main()",
        "f(2) from line 13 in /tmp/s/session.gcn",
        '{2 * "q"} from line 7 in /tmp/s/session.gcn',
    ]


def test_parse_runtime_error_finds_it_after_other_output():
    err = parse_runtime_error("some output\n\n" + RUNTIME)
    assert err.number == 102


def test_parse_runtime_error_of_other_text_is_none():
    assert parse_runtime_error("stopped here\n") is None


def test_parse_translation_errors():
    text = (
        'File /tmp/s/session.gcn; Line 2 # expected expression, found ")"\n'
        'File /tmp/s/session.gcn; Line 5 # expected ")", found end of file\n'
    )
    assert parse_translation_errors(text) == [
        ("/tmp/s/session.gcn", 2, 'expected expression, found ")"'),
        ("/tmp/s/session.gcn", 5, 'expected ")", found end of file'),
    ]


def test_parse_translation_errors_of_other_text_is_empty():
    assert parse_translation_errors("hello\n") == []


def test_filter_passes_on_a_line_end_at_once():
    f = OutputFilter(BEGIN.encode(), END.encode())
    f.feed(b"<<begin>>\n")
    assert f.feed(b"name?\n") == b"name?\n"


def test_filter_ends_the_line_before_an_error_that_follows_partial_output():
    f, shown = feed_all([b"<<begin>>\nabc\nRun-time error 102\nnumeric expected\n"])
    assert shown == b"abc\n"
    assert f.error.startswith(b"Run-time error 102\n")


def test_filter_holds_back_an_error_split_after_its_blank_line():
    f, shown = feed_all([b"<<begin>>\nabc\n\n", b"Run-time err", b"or 102\nnumeric expected\n"])
    assert shown == b"abc\n"
    assert f.error == b"Run-time error 102\nnumeric expected\n"


# --- the end marker's count ---------------------------------------------------


def test_filter_reads_the_number_of_results_after_the_end_marker():
    f, shown = feed_all([b"<<begin>>\n2\n4\n<<end>>2\n"])
    assert shown == b"2\n4\n"
    assert f.finished and f.results == 2


def test_filter_waits_for_the_whole_count():
    f, shown = feed_all([b"<<begin>>\nx\n<<end>>1", b"1\n"])
    assert shown == b"x\n"
    assert f.finished and f.results == 11


def test_program_writes_the_count_with_the_end_marker():
    program = build([], "1 to 3")
    assert f'write("{END}", gconrepl_n)' in program.text


# --- saved_program ------------------------------------------------------------

from dataclasses import replace  # noqa: E402

from gcon_repl.program import saved_program  # noqa: E402


def kept(text, results=0):
    return replace(parse_entry(text), results=results)


def test_saved_program_has_declarations_then_main():
    text = saved_program([kept("procedure f()\n   return 1\nend"), kept("f()", 1)])
    assert text.index("procedure f()") < text.index("procedure main()")
    assert text.rstrip().endswith("end")


def test_saved_input_that_failed_is_a_plain_statement():
    assert "\n   find(\"x\", s)\n" in saved_program([kept('find("x", s)', 0)])


def test_saved_input_that_gave_results_is_driven_with_every():
    assert "\n   every put(L, 1 to 3)\n" in saved_program([kept("put(L, 1 to 3)", 3)])


def test_saved_input_that_reached_the_cap_keeps_the_cap():
    assert "\n   every { seq() } \\ 11\n" in saved_program([kept("seq()", 11)], limit=10)


def test_saved_input_of_several_statements_is_braced():
    text = saved_program([kept("a := 1; b := 2", 1)])
    assert "\n   every {\n      a := 1; b := 2\n   }\n" in text


def test_saved_input_of_several_lines_is_braced():
    text = saved_program([kept("a := 1\nb := 2", 1)])
    assert "\n   every {\n      a := 1\n      b := 2\n   }\n" in text


def test_saved_input_loses_a_comment_at_its_end_which_would_hide_the_brace():
    text = saved_program([kept("seq() # all of them", 11)], limit=10)
    assert "\n   every { seq() } \\ 11\n" in text


def test_saved_literal_that_spans_lines_is_not_reindented():
    source = 's := "a\\\n  b"'
    assert "\n" + source + "\n" in saved_program([kept(source, 1)])


def test_saved_program_uses_the_definitions_in_force():
    text = saved_program(
        [kept("procedure f()\n   return 1\nend"), kept("procedure f()\n   return 2\nend")]
    )
    assert "return 2" in text and "return 1" not in text
