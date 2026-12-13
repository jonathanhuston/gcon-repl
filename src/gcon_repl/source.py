"""Reading Icon and Gcon source as the user types it.

A small tokenizer, and on top of it the two questions the REPL asks of an
input: is it complete, and which parts of it are declarations.

The lexical rules follow Gcon's own notes (design/syntax.md in its source
tree) and the grammar its VS Code extension colours with.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

TRIVIA = ("space", "newline", "comment")

# Reserved words that begin a declaration; none can appear inside an expression.
DECLARATION_WORDS = ("procedure", "record", "global", "link", "invocable")

_AUGMENTABLE = [
    "|||", "||", "--", "++", "**", "~===", "~==", "~=", "===", "==",
    ">>=", ">>", "<<=", "<<", ">=", "<=",
    "-", "+", "*", "/", "%", "^", "=", "<", ">", "?", "&", "@", "|",
]
_OPERATORS = (
    [":=:", "<->", "<-", ":="]
    + [op + ":=" for op in _AUGMENTABLE]
    + _AUGMENTABLE
    + ["+:", "-:", "!", "\\", "~", ".", ",", ";", ":", "(", ")", "[", "]", "{", "}"]
    + ["$(", "$)", "$<", "$>"]
)
_OPERATOR = re.compile("|".join(re.escape(op) for op in sorted(set(_OPERATORS), key=len, reverse=True)))
_NUMBER = re.compile(
    r"\d+[rR][0-9A-Za-z]+"
    r"|\d+\.\d*(?:[eE][+-]?\d+)?"
    r"|\.\d+(?:[eE][+-]?\d+)?"
    r"|\d+(?:[eE][+-]?\d+)?"
)
_IDENT = re.compile(r"[A-Za-z_]\w*")
_SPACE = re.compile(r"[ \t\r\f]+")
_DIRECTIVE = re.compile(r"\$[ \t]*[A-Za-z_][^\n]*")
_DEFINE = re.compile(r"\$[ \t]*define[ \t]+([A-Za-z_]\w*)")

OPENERS = ("(", "[", "{", "$(", "$<")
CLOSERS = (")", "]", "}", "$)", "$>")


@dataclass(frozen=True)
class Token:
    kind: str  # space newline comment directive string cset uset number ident keyword op other
    text: str
    start: int
    closed: bool = True  # a literal that has its closing quote
    continues: bool = False  # a literal that runs on to a line not yet typed

    @property
    def end(self) -> int:
        return self.start + len(self.text)


def _literal(text: str, i: int) -> tuple[int, bool, bool]:
    """Scan the literal whose opening quote is at i: (end, closed, continues)."""
    quote = text[i]
    n = len(text)
    j = i + 1
    while j < n:
        c = text[j]
        if c == "\\":
            if j + 1 >= n:
                return n, False, True  # the newline to come is taken literally
            j += 3 if text[j + 1] == "^" else 2
            if j >= n and text[n - 1] == "\n":
                return n, False, True
            continue
        if c == quote:
            return j + 1, True, False
        if c == "_":
            k = j + 1
            while k < n and text[k] in " \t\r":
                k += 1
            if k >= n:
                return n, False, True
            if text[k] == "\n":
                while k < n and text[k] in " \t\r\n":
                    k += 1
                if k >= n:
                    return n, False, True
                j = k
                continue
            j += 1
            continue
        if c == "\n":
            return j, False, False
        j += 1
    return min(j, n), False, False


def tokenize(text: str) -> list[Token]:
    """Split text into tokens; their texts joined give the text back."""
    tokens: list[Token] = []
    n = len(text)
    i = 0
    line_start = True  # nothing but blanks so far on this line
    while i < n:
        c = text[i]
        if c == "\n":
            tokens.append(Token("newline", c, i))
            i += 1
            line_start = True
            continue
        m = _SPACE.match(text, i)
        if m:
            tokens.append(Token("space", m.group(), i))
            i = m.end()
            continue
        if c == "#":
            j = text.find("\n", i)
            j = n if j < 0 else j
            tokens.append(Token("comment", text[i:j], i))
            i = j
            continue
        was_line_start, line_start = line_start, False
        if c == "$" and was_line_start:
            m = _DIRECTIVE.match(text, i)
            if m:
                tokens.append(Token("directive", m.group(), i))
                i = m.end()
                continue
        if c in "\"'" or (c == "$" and i + 1 < n and text[i + 1] in "\"'"):
            q = i + 1 if c == "$" else i
            j, closed, continues = _literal(text, q)
            if text[q] == '"':
                kind = "string"
            else:
                kind = "uset" if c == "$" else "cset"
            tokens.append(Token(kind, text[i:j], i, closed, continues))
            i = j
            continue
        if c.isdigit() or (c == "." and i + 1 < n and text[i + 1].isdigit()):
            m = _NUMBER.match(text, i)
            tokens.append(Token("number", m.group(), i))
            i = m.end()
            continue
        m = _IDENT.match(text, i)
        if m:
            tokens.append(Token("ident", m.group(), i))
            i = m.end()
            continue
        if c == "&":
            m = _IDENT.match(text, i + 1)
            if m:
                tokens.append(Token("keyword", text[i : m.end()], i))
                i = m.end()
                continue
        m = _OPERATOR.match(text, i)
        if m:
            tokens.append(Token("op", m.group(), i))
            i = m.end()
            continue
        tokens.append(Token("other", c, i))
        i += 1
    return tokens


def significant(text: str) -> list[Token]:
    return [t for t in tokenize(text) if t.kind not in TRIVIA]


def is_complete(text: str) -> bool:
    """Whether Enter should run the input rather than add a line to it.

    Complete means: brackets closed, no string waiting for its continuation
    line, and no procedure waiting for its end. An unclosed quote counts as
    complete, since no further line can close it: Gcon reports it.
    """
    depth = 0
    in_procedure = False
    for t in significant(text):
        if t.continues:
            return False
        if t.kind == "op":
            if t.text in OPENERS:
                depth += 1
            elif t.text in CLOSERS:
                depth -= 1
        elif t.kind == "ident":
            if t.text == "procedure":
                in_procedure = True
            elif t.text == "end":
                in_procedure = False
    return depth <= 0 and not in_procedure


@dataclass(frozen=True)
class Item:
    kind: str  # procedure record global link invocable directive expression
    names: tuple[str, ...]
    text: str
    line: int  # the line of the input on which it starts, from 1


def _begins_declaration(t: Token) -> bool:
    return t.kind == "directive" or (t.kind == "ident" and t.text in DECLARATION_WORDS)


def split_input(text: str) -> list[Item]:
    """Split an input into its declarations and the expressions between them."""
    sig = significant(text)
    items: list[Item] = []
    i = 0
    while i < len(sig):
        t = sig[i]
        names: list[str] = []
        j = i
        if t.kind == "directive":
            kind = "directive"
            m = _DEFINE.match(t.text)
            if m:
                names.append(m.group(1))
        elif t.kind == "ident" and t.text in ("procedure", "record"):
            kind = t.text
            if i + 1 < len(sig) and sig[i + 1].kind == "ident":
                names.append(sig[i + 1].text)
            closer = ("ident", "end") if kind == "procedure" else ("op", ")")
            j = len(sig) - 1
            for k in range(i + 1, len(sig)):
                if (sig[k].kind, sig[k].text) == closer:
                    j = k
                    break
        elif t.kind == "ident" and t.text in ("global", "link", "invocable"):
            kind = t.text
            k = i + 1
            while k < len(sig) and sig[k].kind in ("ident", "string"):
                names.append(sig[k].text)
                j = k
                if k + 1 < len(sig) and sig[k + 1].text == ",":
                    j = k + 1
                    k += 2
                else:
                    break
        else:
            kind = "expression"
            while j + 1 < len(sig) and not _begins_declaration(sig[j + 1]):
                j += 1
        line = text.count("\n", 0, t.start) + 1
        items.append(Item(kind, tuple(names), text[t.start : sig[j].end].rstrip(), line))
        i = j + 1
    return items
