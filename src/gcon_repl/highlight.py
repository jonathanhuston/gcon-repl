"""Which colour each part of an input gets.

The kinds follow the scopes of the TextMate grammar that Gcon's VS Code
extension colours with (editors/vscode/syntaxes/gcon.tmLanguage.json in
Gcon's source tree); SCOPES records which scope each kind stands for. One
thing is added: `with`, a reserved word in Gcon that the grammar leaves plain.
"""

from __future__ import annotations

import re

from .builtins import FUNCTIONS
from .source import tokenize

SCOPES = {
    "comment": "comment.line.number-sign.icon",
    "directive": "keyword.control.directive.icon",
    "string": "string.quoted.double.icon",
    "cset": "string.quoted.single.cset.icon",
    "uset": "string.quoted.single.uset.icon",
    "escape": "constant.character.escape.icon",
    "number": "constant.numeric.icon",
    "keyword": "variable.language.keyword.icon",
    "control": "keyword.control.icon",
    "word-operator": "keyword.operator.word.icon",
    "declaration": "storage.type.function.icon",
    "other-keyword": "keyword.other.icon",
    "modifier": "storage.modifier.icon",
    "function-name": "entity.name.function.icon",
    "type-name": "entity.name.type.icon",
    "builtin": "support.function.builtin.icon",
    "call": "entity.name.function.call.icon",
    "member": "variable.other.member.icon",
    "variable": "variable.other.icon",
    "assignment": "keyword.operator.assignment.icon",
    "operator": "keyword.operator.icon",
    "separator": "punctuation.separator.icon",
}

CONTROL = frozenset(
    "if then else case of default while until every repeat do break next return suspend fail"
    " create".split()
)
WORD_OPERATORS = frozenset(("not", "to", "by"))
DECLARATIONS = frozenset(("procedure", "record"))
OTHER_KEYWORDS = frozenset(("end", "link", "invocable"))
MODIFIERS = frozenset(("global", "local", "static", "initial"))
GCON_RESERVED = frozenset(("with",))
RESERVED = CONTROL | WORD_OPERATORS | DECLARATIONS | OTHER_KEYWORDS | MODIFIERS

ICON95_FUNCTIONS = frozenset(name for name, f in FUNCTIONS.items() if not f[3])

_SEPARATORS = frozenset((",", ";", ":"))
_BRACKETS = frozenset(("(", ")", "[", "]", "{", "}", "$(", "$)", "$<", "$>"))
_ESCAPE = re.compile(r"\\(\^.|[0-7]{1,3}|x[0-9A-Fa-f]{1,2}|.)", re.DOTALL)
_GCON_ESCAPE = re.compile(r"\\(\^.|[0-7]{1,3}|x[0-9A-Fa-f]{1,2}|\[[0-9A-Fa-f]{1,6}\]|.)", re.DOTALL)
_USET_PART = re.compile(_GCON_ESCAPE.pattern + r"|\.\.", re.DOTALL)


def _literal(kind: str, text: str, dollar: bool) -> list[tuple[str, str]]:
    if kind == "uset":
        pattern = _USET_PART
    else:
        pattern = _GCON_ESCAPE if dollar else _ESCAPE
    parts: list[tuple[str, str]] = []
    at = 0
    for m in pattern.finditer(text):
        if m.start() > at:
            parts.append((kind, text[at : m.start()]))
        parts.append(("operator" if m.group() == ".." else "escape", m.group()))
        at = m.end()
    if at < len(text):
        parts.append((kind, text[at:]))
    return parts


def classify(text: str, *, icon95: bool = False) -> list[tuple[str, str]]:
    """Split text into (kind, part) pairs; a kind of "" is left plain."""
    functions = ICON95_FUNCTIONS if icon95 else FUNCTIONS
    tokens = tokenize(text)
    significant = [i for i, t in enumerate(tokens) if t.kind not in ("space", "newline", "comment")]
    before = {}  # index of a token -> the significant token before it
    after = {}
    for a, b in zip(significant, significant[1:]):
        after[a] = tokens[b]
        before[b] = tokens[a]

    out: list[tuple[str, str]] = []
    for i, t in enumerate(tokens):
        if t.kind in ("space", "newline", "other"):
            out.append(("", t.text))
        elif t.kind == "comment":
            out.append(("comment", t.text))
        elif t.kind == "directive":
            word = re.match(r"\$\s*\w+", t.text).group()
            out.append(("directive", word))
            if len(word) < len(t.text):
                out.append(("", t.text[len(word) :]))
        elif t.kind in ("string", "cset", "uset"):
            dollar = t.text.startswith("$")
            if dollar and icon95:
                out.append(("", "$"))
                out.extend(_literal("string" if t.kind == "string" else "cset", t.text[1:], False))
            else:
                out.extend(_literal(t.kind, t.text, dollar))
        elif t.kind == "number":
            out.append(("number", t.text))
        elif t.kind == "keyword":
            out.append(("keyword", t.text))
        elif t.kind == "op":
            if t.text in _BRACKETS or t.text == ".":
                out.append(("", t.text))
            elif t.text in _SEPARATORS:
                out.append(("separator", t.text))
            elif t.text.endswith(":=") or t.text in (":=:", "<->", "<-"):
                out.append(("assignment", t.text))
            else:
                out.append(("operator", t.text))
        else:
            out.append((_word(t.text, before.get(i), after.get(i), functions, icon95), t.text))
    return out


def _word(word, previous, following, functions, icon95) -> str:
    if word in CONTROL or (word in GCON_RESERVED and not icon95):
        return "control"
    if word in WORD_OPERATORS:
        return "word-operator"
    if word in DECLARATIONS:
        return "declaration"
    if word in OTHER_KEYWORDS:
        return "other-keyword"
    if word in MODIFIERS:
        return "modifier"
    if previous is not None and previous.kind == "ident":
        if previous.text == "procedure":
            return "function-name"
        if previous.text == "record":
            return "type-name"
    if following is not None and following.text == "(" and word in functions:
        return "builtin"
    if following is not None and following.text in ("(", "{"):
        return "call"
    if previous is not None and previous.kind == "op" and previous.text == ".":
        return "member"
    return "variable"
