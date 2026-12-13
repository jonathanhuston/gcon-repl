"""The script that takes the prompt's colours from a VS Code theme file."""

import importlib.util
import json
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "gen_theme.py"
spec = importlib.util.spec_from_file_location("gen_theme", SCRIPT)
gen_theme = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gen_theme)


def rule(scope, **settings):
    return {"scope": scope, "settings": settings}


def test_a_rule_applies_to_scopes_beneath_its_own():
    rules = [rule("string", foreground="#111111")]
    assert gen_theme.resolve(rules, "string.quoted.double.icon") == "#111111"


def test_a_rule_does_not_apply_to_a_scope_that_merely_starts_alike():
    rules = [rule("string", foreground="#111111")]
    assert gen_theme.resolve(rules, "stringent.icon") == ""


def test_the_more_specific_rule_wins_wherever_it_comes():
    rules = [
        rule("keyword.control", foreground="#222222"),
        rule("keyword", foreground="#111111"),
    ]
    assert gen_theme.resolve(rules, "keyword.control.icon") == "#222222"


def test_of_two_equally_specific_rules_the_later_wins():
    rules = [rule("comment", foreground="#111111"), rule(["x", "comment"], foreground="#222222")]
    assert gen_theme.resolve(rules, "comment.line.icon") == "#222222"


def test_scopes_may_be_given_as_one_comma_separated_string():
    rules = [rule("comment, string", foreground="#111111")]
    assert gen_theme.resolve(rules, "string.quoted") == "#111111"


def test_font_style_comes_from_its_own_most_specific_rule():
    rules = [
        rule("comment", fontStyle="italic"),
        rule("comment.line", foreground="#111111"),
    ]
    assert gen_theme.resolve(rules, "comment.line.icon") == "#111111 italic"


def test_an_empty_font_style_clears_one_set_more_generally():
    rules = [rule("keyword", fontStyle="bold"), rule("keyword.operator", fontStyle="")]
    assert gen_theme.resolve(rules, "keyword.operator.icon") == ""


def test_a_selector_that_needs_a_parent_scope_is_passed_over():
    rules = [rule("meta.embedded string", foreground="#111111")]
    assert gen_theme.resolve(rules, "string.quoted") == ""


def test_colours_are_written_in_lower_case():
    assert gen_theme.resolve([rule("string", foreground="#A5D6FF")], "string") == "#a5d6ff"


def test_a_theme_file_is_read_with_the_themes_it_includes(tmp_path):
    (tmp_path / "base.json").write_text(
        '{\n  // the base\n  "name": "Base",\n'
        '  "tokenColors": [{"scope": "string", "settings": {"foreground": "#111111"}},],\n}\n'
    )
    (tmp_path / "top.json").write_text(
        json.dumps(
            {
                "name": "Top",
                "include": "./base.json",
                "tokenColors": [{"scope": "comment", "settings": {"foreground": "#222222"}}],
            }
        )
    )
    name, rules = gen_theme.load_theme(tmp_path / "top.json")
    assert name == "Top"
    assert [r["scope"] for r in rules] == ["string", "comment"]


def test_the_generated_colours_are_for_the_kinds_the_highlighter_gives():
    from gcon_repl.highlight import SCOPES
    from gcon_repl.theme import COLORS, THEME

    assert THEME
    assert set(COLORS) == set(SCOPES)
    assert COLORS["string"].startswith("#")
