"""The prompt, driven by typing keys into it through a pipe."""

import threading
from pathlib import Path

import pytest
from prompt_toolkit.document import Document
from prompt_toolkit.history import InMemoryHistory
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.output import DummyOutput

from gcon_repl.program import parse_entry
from gcon_repl.prompt import (
    GconLexer,
    PromptReader,
    completion_candidates,
    history_path,
    names_in,
)

ENTER = "\r"
ALT_ENTER = "\x1b\r"
CTRL_C = "\x03"
CTRL_D = "\x04"
TAB = "\t"


def typing(keys, names=(), history=None, then=None):
    """What the prompt returns for the keys typed; `then` is typed a moment later."""
    with create_pipe_input() as pipe:
        pipe.send_text(keys)
        if then is not None:
            threading.Timer(0.3, pipe.send_text, (then,)).start()
        reader = PromptReader(
            names=lambda: list(names),
            history=history or InMemoryHistory(),
            input=pipe,
            output=DummyOutput(),
        )
        return reader()


# --- keys -----------------------------------------------------------------------


def test_enter_runs_a_complete_input():
    assert typing("1 + 1" + ENTER) == "1 + 1"


def test_enter_adds_a_line_while_the_input_is_incomplete():
    text = typing("procedure f()" + ENTER + "return 1" + ENTER + "end" + ENTER)
    assert text == "procedure f()\nreturn 1\nend"


def test_a_new_line_keeps_the_indentation_of_the_one_before():
    text = typing("x := [" + ENTER + "   1," + ENTER + "2]" + ENTER)
    assert text == "x := [\n   1,\n   2]"


def test_alt_enter_always_adds_a_line():
    assert typing("1 +" + ALT_ENTER + "2" + ENTER) == "1 +\n2"


def test_enter_runs_a_command_whatever_its_brackets():
    assert typing(":doc find(" + ENTER) == ":doc find("


def test_ctrl_d_on_an_empty_line_ends_the_input():
    with pytest.raises(EOFError):
        typing(CTRL_D)


def test_ctrl_c_abandons_the_input():
    with pytest.raises(KeyboardInterrupt):
        typing("abc" + CTRL_C)


def test_tab_completes_a_built_in_name():
    assert typing("upt" + TAB, then=ENTER) == "upto"


def test_tab_completes_a_name_from_the_session():
    assert typing("dou" + TAB, names=["double"], then=ENTER) == "double"


def test_inputs_go_into_the_history():
    history = InMemoryHistory()
    typing("1 + 1" + ENTER, history=history)
    assert history.get_strings() == ["1 + 1"]


# --- colouring ------------------------------------------------------------------


def test_lexer_styles_each_line():
    line = GconLexer().lex_document(Document('s := "a"\nfind(s) # note'))
    assert line(0) == [
        ("class:gcon.variable", "s"),
        ("", " "),
        ("class:gcon.assignment", ":="),
        ("", " "),
        ("class:gcon.string", '"a"'),
    ]
    assert line(1)[0] == ("class:gcon.builtin", "find")
    assert line(1)[-1] == ("class:gcon.comment", "# note")


def test_lexer_carries_a_literal_over_a_line_break():
    line = GconLexer().lex_document(Document('"abc_\n   def"'))
    assert line(0) == [("class:gcon.string", '"abc_')]
    assert line(1) == [("class:gcon.string", '   def"')]


def test_lexer_leaves_commands_plain():
    line = GconLexer().lex_document(Document(":doc find"))
    assert line(0) == [("", ":doc find")]


# --- completion -----------------------------------------------------------------


def words(before, names=(), **options):
    return [word for word, _ in completion_candidates(before, names, **options)[1]]


def test_completion_offers_built_ins_reserved_words_and_session_names():
    assert words("x := re", names=["result"]) == [
        "read", "reads", "real", "record", "remove", "rename", "repeat", "repl", "result",
        "return", "reverse",
    ]


def test_completion_gives_the_part_already_typed():
    assert completion_candidates("x := re", [])[0] == "re"


def test_completion_of_keywords():
    assert words("&su") == ["&subject"]
    assert "&uset" in words("&u")
    assert "&uset" not in words("&u", icon95=True)


def test_completion_of_commands():
    assert words(":h") == [":help", ":history"]


def test_completion_shows_a_built_ins_signature():
    assert dict(completion_candidates("upt", [])[1])["upto"] == "upto(c,s,i1,i2)"


def test_no_completion_with_nothing_typed():
    assert words("x := ") == []


def test_no_completion_inside_a_string_or_a_comment():
    assert words('"re') == []
    assert words("x # re") == []


def test_gcon_additions_are_not_offered_in_icon95():
    assert "uchar" in words("uch")
    assert "uchar" not in words("uch", icon95=True)


# --- session names --------------------------------------------------------------


def test_names_in_a_session():
    entries = [
        parse_entry('s := "banana"'),
        parse_entry("procedure double(x)\n   return 2 * x\nend"),
        parse_entry("global total"),
        parse_entry("every write(find(s))"),
    ]
    assert names_in(entries) == ["double", "s", "total", "x"]


# --- history file ---------------------------------------------------------------


def test_history_file_is_in_the_state_directory():
    assert history_path({"XDG_STATE_HOME": "/state"}, home=Path("/home/u")) == Path(
        "/state/gcon-repl/history"
    )


def test_history_file_defaults_to_local_state():
    assert history_path({}, home=Path("/home/u")) == Path("/home/u/.local/state/gcon-repl/history")


def test_end_typed_on_an_indented_line_goes_back_to_the_margin():
    text = typing("procedure f()" + ENTER + "   return 1" + ENTER + "end" + ENTER)
    assert text == "procedure f()\n   return 1\nend"


def test_continuation_lines_have_their_own_prompt():
    from gcon_repl.prompt import CONTINUATION, _continuation

    assert _continuation(6, 1, False) == [("class:continuation", CONTINUATION)]
    assert _continuation(6, 1, True) == [("", "      ")]


def test_the_prompts_colours_are_the_themes():
    from gcon_repl.prompt import STYLE
    from gcon_repl.theme import COLORS

    assert all(STYLE[f"gcon.{kind}"] == style for kind, style in COLORS.items())


def test_colour_depth_follows_what_the_terminal_says_it_can_do():
    from prompt_toolkit.output import ColorDepth

    from gcon_repl.prompt import color_depth

    assert color_depth(False, {"COLORTERM": "truecolor"}) == ColorDepth.DEPTH_1_BIT
    assert color_depth(True, {"COLORTERM": "truecolor"}) == ColorDepth.DEPTH_24_BIT
    assert color_depth(True, {"COLORTERM": "24bit"}) == ColorDepth.DEPTH_24_BIT
    assert color_depth(True, {}) is None  # prompt_toolkit's own choice: 256 colours
