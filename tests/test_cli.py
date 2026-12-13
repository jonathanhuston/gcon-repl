import shutil

import pytest

from gcon_repl.cli import PlainReader, build_parser, loop
from gcon_repl.engine import Session

needs_gcon = pytest.mark.skipif(shutil.which("gcon") is None, reason="gcon is not installed")


def reader_over(lines):
    """A stand-in for input(): hands out lines, noting the prompts, then ends."""
    prompts = []
    pending = iter(lines)

    def read(prompt):
        prompts.append(prompt)
        try:
            return next(pending)
        except StopIteration:
            raise EOFError from None

    return read, prompts


def inputs_over(texts):
    pending = iter(texts)

    def read_input():
        try:
            return next(pending)
        except StopIteration:
            raise EOFError from None

    return read_input


# --- PlainReader ----------------------------------------------------------------


def test_plain_reader_gives_a_complete_line_at_once():
    read, prompts = reader_over(["1 + 1"])
    assert PlainReader(read)() == "1 + 1"
    assert prompts == ["gcon> "]


def test_plain_reader_gathers_lines_until_the_input_is_complete():
    read, prompts = reader_over(["procedure double(x)", "   return 2 * x", "end"])
    assert PlainReader(read)() == "procedure double(x)\n   return 2 * x\nend"
    assert prompts == ["gcon> ", "....  ", "....  "]


def test_plain_reader_gives_a_command_at_once_whatever_its_brackets():
    read, _ = reader_over([":doc find("])
    assert PlainReader(read)() == ":doc find("


def test_plain_reader_ends_at_end_of_file():
    read, _ = reader_over([])
    with pytest.raises(EOFError):
        PlainReader(read)()


# --- loop -----------------------------------------------------------------------


@needs_gcon
def test_loop_runs_the_session_in_the_handoff():
    session = Session()
    written = []
    try:
        loop(
            session,
            inputs_over(
                [
                    's := "banana"',
                    'find("an", s)',
                    'find("an", s) = 10',
                    "s ? { tab(upto('n')); tab(0) }",
                    "procedure double(x)\n   return 2 * x\nend",
                    "double(21)",
                ]
            ),
            written.append,
        )
    finally:
        session.close()
    assert "".join(written) == '"banana"\n2\n4\nfails\n"nana"\n42\n'


@needs_gcon
def test_loop_prints_error_messages_and_goes_on():
    session = Session()
    written = []
    try:
        loop(session, inputs_over(["x := (1 + )", "2"]), written.append)
    finally:
        session.close()
    assert "".join(written) == 'syntax error: expected expression, found ")"\n2\n'


def test_loop_runs_commands_and_leaves_on_quit():
    session = Session()
    written = []
    try:
        loop(session, inputs_over([":history", ":quit", ":history"]), written.append)
    finally:
        session.close()
    assert "".join(written) == "Nothing yet.\n"


def test_loop_abandons_an_input_on_ctrl_c_and_goes_on():
    session = Session()
    written = []
    calls = iter([KeyboardInterrupt, ":history"])

    def read_input():
        try:
            step = next(calls)
        except StopIteration:
            raise EOFError from None
        if step is KeyboardInterrupt:
            raise KeyboardInterrupt
        return step

    try:
        loop(session, read_input, written.append)
    finally:
        session.close()
    assert "".join(written) == "Nothing yet.\n"


# --- options --------------------------------------------------------------------


def test_options_default_to_gcon_without_graphics():
    options = build_parser().parse_args([])
    assert (options.icon95, options.graphics, options.gcon, options.no_color, options.plain) == (
        False,
        False,
        "gcon",
        False,
        False,
    )


def test_options_can_be_set():
    options = build_parser().parse_args(
        ["--icon95", "--graphics", "--gcon", "/opt/gcon", "--no-color", "--plain"]
    )
    assert (options.icon95, options.graphics, options.gcon, options.no_color, options.plain) == (
        True,
        True,
        "/opt/gcon",
        True,
        True,
    )


# --- colour ---------------------------------------------------------------------


def test_colour_is_on_by_default():
    from gcon_repl.cli import wants_color

    assert wants_color(build_parser().parse_args([]), {})


def test_no_color_flag_turns_colour_off():
    from gcon_repl.cli import wants_color

    assert not wants_color(build_parser().parse_args(["--no-color"]), {})


def test_no_color_in_the_environment_turns_colour_off():
    from gcon_repl.cli import wants_color

    assert not wants_color(build_parser().parse_args([]), {"NO_COLOR": "1"})
    assert wants_color(build_parser().parse_args([]), {"NO_COLOR": ""})
