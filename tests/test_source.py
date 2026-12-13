from gcon_repl.source import is_complete, split_input, tokenize


def kinds(text):
    return [(t.kind, t.text) for t in tokenize(text) if t.kind not in ("space", "newline")]


# --- tokenize ---------------------------------------------------------------


def test_tokens_rebuild_the_text():
    text = 's := "a\\"b" || \'c\' # note\n$define N 3\nx := 16rFF + .5 ~=== &null\n'
    assert "".join(t.text for t in tokenize(text)) == text


def test_string_with_escaped_quote_is_one_token():
    assert kinds(r'"a\"b"') == [("string", r'"a\"b"')]


def test_caret_escape_takes_one_more_character():
    assert kinds(r'"\^""') == [("string", r'"\^""')]


def test_hash_inside_a_string_is_not_a_comment():
    assert kinds('"#" # real') == [("string", '"#"'), ("comment", "# real")]


def test_cset_and_uset_literals():
    assert kinds("'abc' $'a..z'") == [("cset", "'abc'"), ("uset", "$'a..z'")]


def test_dollar_string_is_a_string():
    assert kinds('$"caf\\[e9]"') == [("string", '$"caf\\[e9]"')]


def test_keyword_is_ampersand_and_name():
    assert kinds("&subject & x") == [("keyword", "&subject"), ("op", "&"), ("ident", "x")]


def test_numbers():
    assert kinds("16rFF 1.5E-3 .5 10 1e10") == [
        ("number", "16rFF"),
        ("number", "1.5E-3"),
        ("number", ".5"),
        ("number", "10"),
        ("number", "1e10"),
    ]


def test_operators_are_matched_greedily():
    assert kinds("a ~=== b |||:= c :=: d") == [
        ("ident", "a"),
        ("op", "~==="),
        ("ident", "b"),
        ("op", "|||:="),
        ("ident", "c"),
        ("op", ":=:"),
        ("ident", "d"),
    ]


def test_directive_is_the_whole_line():
    assert kinds("  $define N 3\nx") == [("directive", "$define N 3"), ("ident", "x")]


def test_dollar_paren_at_line_start_is_not_a_directive():
    assert kinds("$( x $)") == [("op", "$("), ("ident", "x"), ("op", "$)")]


def test_unclosed_string_ends_at_the_newline():
    toks = [t for t in tokenize('"abc\nx') if t.kind == "string"]
    assert toks[0].text == '"abc'
    assert not toks[0].closed
    assert not toks[0].continues


def test_underscore_continues_a_string_onto_the_next_line():
    toks = [t for t in tokenize('"abc_\n   def" x') if t.kind == "string"]
    assert toks[0].text == '"abc_\n   def"'
    assert toks[0].closed


def test_string_waiting_for_its_continuation_line():
    toks = tokenize('"abc_  ')
    assert toks[-1].kind == "string"
    assert toks[-1].continues


# --- is_complete ------------------------------------------------------------


def test_simple_expression_is_complete():
    assert is_complete('s := "banana"')


def test_blank_input_is_complete():
    assert is_complete("   ")


def test_open_bracket_is_incomplete():
    assert not is_complete("x := [1, 2,")
    assert not is_complete("s ? {")
    assert not is_complete("f(1,")


def test_closed_brackets_over_lines_are_complete():
    assert is_complete("s ? {\n   tab(0)\n}")


def test_bracket_inside_a_string_or_comment_does_not_count():
    assert is_complete('write("(")')
    assert is_complete("x := 1 # (")
    assert is_complete("upto('[')")


def test_procedure_needs_its_end():
    assert not is_complete("procedure double(x)")
    assert not is_complete("procedure double(x)\n   return 2 * x")
    assert is_complete("procedure double(x)\n   return 2 * x\nend")


def test_string_awaiting_continuation_is_incomplete():
    assert not is_complete('s := "abc_')


def test_unclosed_quote_is_left_for_gcon_to_report():
    # Another line cannot close it, so do not keep the user waiting.
    assert is_complete('s := "abc')


def test_dollar_digraph_brackets_count():
    assert not is_complete("x := $<1, 2")
    assert is_complete("x := $<1, 2$>")


# --- split_input ------------------------------------------------------------


def items(text):
    return [(i.kind, i.names, i.text, i.line) for i in split_input(text)]


def test_expression_is_one_item():
    assert items("find(\"an\", s)") == [("expression", (), 'find("an", s)', 1)]


def test_procedure_is_a_declaration_named_after_itself():
    text = "procedure double(x)\n   return 2 * x\nend"
    assert items(text) == [("procedure", ("double",), text, 1)]


def test_record_declaration():
    assert items("record point(x, y)") == [("record", ("point",), "record point(x, y)", 1)]


def test_global_lists_its_names():
    assert items("global a, b,\n   c") == [("global", ("a", "b", "c"), "global a, b,\n   c", 1)]


def test_link_and_invocable():
    assert items('link strings, "my lib"\ninvocable all') == [
        ("link", ("strings", '"my lib"'), 'link strings, "my lib"', 1),
        ("invocable", ("all",), "invocable all", 2),
    ]


def test_define_is_named_after_its_symbol():
    assert items("$define N 3") == [("directive", ("N",), "$define N 3", 1)]


def test_other_directives_have_no_name():
    assert items("$include \"x.icn\"") == [("directive", (), '$include "x.icn"', 1)]


def test_declaration_then_expression():
    text = "procedure f()\n   return 1\nend\nf() + 1"
    assert items(text) == [
        ("procedure", ("f",), "procedure f()\n   return 1\nend", 1),
        ("expression", (), "f() + 1", 4),
    ]


def test_expression_keeps_its_lines_together():
    text = "a := 1\nb := 2\nglobal g\nc := 3"
    assert items(text) == [
        ("expression", (), "a := 1\nb := 2", 1),
        ("global", ("g",), "global g", 3),
        ("expression", (), "c := 3", 4),
    ]


def test_blank_input_has_no_items():
    assert items("  \n ") == []


def test_comment_only_input_has_no_items():
    assert items("# just a note") == []


def test_the_word_end_inside_a_string_does_not_end_a_procedure():
    text = 'procedure f()\n   write("end")\nend'
    assert items(text) == [("procedure", ("f",), text, 1)]
