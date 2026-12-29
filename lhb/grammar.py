"""The answer grammar: a short text that stands for many answers.

    (a | b)   one of these            [a]     can be left out
    {name}    a shared set            ~ a     accepted with a note
    ! a       a known mistake         :: id   the note, at the end of the line
"""

import re
from dataclasses import dataclass

LIMIT = 5000
TOKEN = re.compile(r"[()\[\]|]|\{[^{}]*\}|[^()\[\]|{}]+|[{}]")
KINDS = {"~": "noted", "!": "mistake"}


class GrammarError(ValueError):
    pass


@dataclass
class Line:
    kind: str           # "right", "noted" or "mistake"
    note: str | None
    answers: list


def split(line):
    """The kind, the grammar and the note of one line."""
    text, mark, note = line.partition("::")
    text = text.strip()
    kind = "right"
    if text[:1] in KINDS:
        kind, text = KINDS[text[0]], text[1:].strip()
    if not text:
        raise GrammarError("the line has no answer")
    if mark and not note.strip():
        raise GrammarError("there is no note after `::`")
    return kind, text, note.strip() or None


def expand(text, sets=None):
    """All answers of a grammar, each one time, in the order of the grammar."""
    tokens = TOKEN.findall(text)
    answers, place = _choice(tokens, 0, sets or {})
    if place < len(tokens):
        raise GrammarError(f"`{tokens[place]}` has no partner")
    return list(dict.fromkeys(" ".join(a.split()) for a in answers))


def _limit(answers):
    if len(answers) > LIMIT:
        raise GrammarError(f"the grammar makes more than {LIMIT} answers")
    return answers


def _choice(tokens, place, sets):
    found, place = _sequence(tokens, place, sets)
    while place < len(tokens) and tokens[place] == "|":
        more, place = _sequence(tokens, place + 1, sets)
        found = _limit(found + more)
    return found, place


def _sequence(tokens, place, sets):
    found = [""]
    while place < len(tokens) and tokens[place] not in ("|", ")", "]"):
        token = tokens[place]
        if token in ("(", "["):
            close = ")" if token == "(" else "]"
            part, place = _choice(tokens, place + 1, sets)
            if place >= len(tokens) or tokens[place] != close:
                raise GrammarError(f"`{token}` has no partner")
            if token == "[":
                part = [*part, ""]
        elif token.startswith("{"):
            name = token[1:-1].strip()
            if name not in sets:
                raise GrammarError(f"there is no shared set `{name}`")
            part = sets[name]
        elif token == "}":
            raise GrammarError("`}` has no partner")
        else:
            part = [token]
        if len(found) * len(part) > LIMIT:
            raise GrammarError(f"the grammar makes more than {LIMIT} answers")
        found = [a + b for a in found for b in part]
        place += 1
    return found, place


def read(lines, sets=None):
    """The lines of one question."""
    out = []
    for line in lines:
        kind, text, note = split(line)
        out.append(Line(kind, note, expand(text, sets)))
    if sum(len(x.answers) for x in out) > LIMIT:
        raise GrammarError(f"the lines together make more than {LIMIT} answers")
    return out
