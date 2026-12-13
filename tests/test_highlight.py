"""Colouring follows the scopes of Gcon's VS Code grammar (gcon.tmLanguage.json)."""

from gcon_repl.builtins import FUNCTIONS, GCON_VERSION, KEYWORDS
from gcon_repl.highlight import classify


def kinds(text, **options):
    """The coloured parts: what is left plain (blanks, brackets) is dropped."""
    return [(kind, part) for kind, part in classify(text, **options) if kind]


def test_classify_gives_back_all_the_text():
    text = 's := "a\\tb" || \'c\' # note\n$define N 3\nevery write(find("an", s))\n'
    assert "".join(part for _, part in classify(text)) == text


def test_generated_catalogue_has_the_usual_names():
    assert GCON_VERSION.startswith("v")
    assert "find" in FUNCTIONS and "open" in FUNCTIONS and "uchar" in FUNCTIONS
    assert "subject" in KEYWORDS and "uset" in KEYWORDS


def test_comment():
    assert kinds("# a note") == [("comment", "# a note")]


def test_string_and_its_escapes():
    assert kinds(r'"a\tb\x41"') == [
        ("string", '"a'),
        ("escape", r"\t"),
        ("string", "b"),
        ("escape", r"\x41"),
        ("string", '"'),
    ]


def test_cset():
    assert kinds("'abc'") == [("cset", "'abc'")]


def test_uset_with_a_range_and_a_code_point():
    assert kinds(r"$'a..z\[e9]'") == [
        ("uset", "$'a"),
        ("operator", ".."),
        ("uset", "z"),
        ("escape", r"\[e9]"),
        ("uset", "'"),
    ]


def test_bracket_escape_is_only_in_dollar_literals():
    assert kinds(r'"\[e9]"') == [("string", '"'), ("escape", r"\["), ("string", 'e9]"')]


def test_number_and_keyword():
    assert kinds("16rFF + &pos") == [
        ("number", "16rFF"),
        ("operator", "+"),
        ("keyword", "&pos"),
    ]


def test_control_words_and_word_operators():
    assert kinds("every i := 1 to 3 do next") == [
        ("control", "every"),
        ("variable", "i"),
        ("assignment", ":="),
        ("number", "1"),
        ("word-operator", "to"),
        ("number", "3"),
        ("control", "do"),
        ("control", "next"),
    ]


def test_builtin_is_a_builtin_only_when_called():
    assert kinds("find(s)") == [("builtin", "find"), ("variable", "s")]
    assert kinds("find") == [("variable", "find")]


def test_call_of_something_else():
    assert kinds("double (21)") == [("call", "double"), ("number", "21")]
    assert kinds("p{1}") == [("call", "p"), ("number", "1")]


def test_gcon_additions_are_builtins_in_gcon_only():
    assert kinds("uchar(233)")[0] == ("builtin", "uchar")
    assert kinds("uchar(233)", icon95=True)[0] == ("call", "uchar")


def test_with_is_a_reserved_word_in_gcon_only():
    assert kinds("with")[0] == ("control", "with")
    assert kinds("with", icon95=True)[0] == ("variable", "with")


def test_dollar_literal_is_not_one_in_icon95():
    assert classify("$'a'", icon95=True) == [("", "$"), ("cset", "'a'")]


def test_procedure_declaration():
    assert kinds("procedure double(x)\n   local y\nend") == [
        ("declaration", "procedure"),
        ("function-name", "double"),
        ("variable", "x"),
        ("modifier", "local"),
        ("variable", "y"),
        ("other-keyword", "end"),
    ]


def test_record_declaration():
    assert kinds("record point(x, y)") == [
        ("declaration", "record"),
        ("type-name", "point"),
        ("variable", "x"),
        ("separator", ","),
        ("variable", "y"),
    ]


def test_field_reference():
    assert kinds("p.x") == [("variable", "p"), ("member", "x")]


def test_directive_word_is_coloured_and_the_rest_is_not():
    assert classify("$define N 3") == [("directive", "$define"), ("", " N 3")]


def test_assignment_operators_and_others():
    assert kinds("a ||:= b ~=== c") == [
        ("variable", "a"),
        ("assignment", "||:="),
        ("variable", "b"),
        ("operator", "~==="),
        ("variable", "c"),
    ]


def test_brackets_are_plain():
    assert classify("[]") == [("", "["), ("", "]")]
