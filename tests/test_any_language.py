"""A new language needs data and no code. The language of this test does not exist."""

import ast
import pathlib
import re

from test_new import edit

import lhb
from lhb.__main__ import main
from lhb.check import check
from lhb.data import Courses

SOURCE = pathlib.Path(lhb.__file__).parent


def errors(root):
    return [str(p) for p in check(Courses(root)) if p.level == "error"]


def test_a_language_from_zero_to_a_checked_unit(root, capsys):
    """Georgian letters, no spaces between words, and one reading: no course of ours has this mix."""
    def run(*args):
        return main(["--root", str(root), *args])

    names = ["--name", "ენა", "--english", "Testish", "--iso", "qaa"]
    assert run("new", "language", "xx", *names, "--script", "Geor") == 0
    assert "Next: write `varieties`" in capsys.readouterr().out
    assert errors(root) == []

    folder = root / "languages/xx"
    edit(folder / "language.yaml", ('main: "?"', 'main: "Test Town"'),
         ("spaces: words", "read_by: expert\nspaces: none\n"
          "readings:\n  latin: {name: {en: Latin letters}, accept_until: a1-u05}"))
    edit(folder / "sounds.yaml", ("contrasts: []", "contrasts:\n"
         "  - {id: xx.s.t-th, kind: consonant, items: [ტ, თ], examples: [[ტა, თა]]}"))
    edit(folder / "plan.yaml", ('can_do: "?"', "can_do: greet a person"))
    capsys.readouterr()
    assert run("status", "xx") == 0
    assert "Next: run `lhb new pair xx-from-en`" in capsys.readouterr().out
    assert run("new", "pair", "xx-from-en") == 0
    assert run("new", "unit", "xx", "a1-u01") == 0
    assert errors(root) == []

    edit(folder / "units/a1-u01.yaml",
         ("state: draft", "state: checked"),
         ("words: []", "words:\n  - {id: xx.w.a, text: ალა, kind: verb, readings: {latin: ala}}\n"
                       "  - {id: xx.w.b, text: ბო, kind: noun, readings: {latin: bo}}"),
         ("patterns: []", "patterns:\n  - {id: xx.p.a-b, form: 'ალა + [thing]', examples: [xx-a1-u01-s01]}"),
         ("sentences: []", "sentences:\n"
                           "  - {id: xx-a1-u01-s01, text: ალაბო., words: [ალა, ბო], readings: {latin: [ala, bo]}}\n"
                           "  - {id: xx-a1-u01-s02, text: ბო, words: [ბო], readings: {latin: [bo]}}"),
         ("scene: {lines: []}", "scene: {lines: [xx-a1-u01-s01, xx-a1-u01-s02]}\n"
                                "story: {title: ბო, lines: [xx-a1-u01-s01, xx-a1-u01-s02, xx-a1-u01-s01]}\n"
                                "task: {model: [[xx-a1-u01-s01]]}"))
    capsys.readouterr()
    assert run("new", "unit", "xx", "a1-u01") == 0
    assert "5 records to write" in capsys.readouterr().out

    pair = root / "pairs/xx-from-en/units/a1-u01.yaml"
    assert "  # ალაბო." in pair.read_text(encoding="utf-8")
    edit(pair, ("state: draft", "state: checked"), ('can_do: ""', "can_do: I can greet a person."),
         ('xx.w.a: ""', "xx.w.a: greet"), ('xx.w.b: ""', "xx.w.b: friend"),
         ('{title: "", text: ""}', "{title: Greet, text: Say the verb and then the thing.}"),
         ('s01: {meaning: ""}', "s01: {meaning: Hello friend.}"), ('s02: {meaning: ""}', "s02: {meaning: Friend.}"))
    with pair.open("a", encoding="utf-8") as f:
        f.write("say_in:\n  - id: xx-from-en-a1-u01-q01\n    of: xx-a1-u01-s01\n    situation: Greet your friend.\n"
                "    answers: ['ალა [ბო]']\n    right: [ალაბო, ალა ბო, ალა]\n    wrong: [ბო, ბოალა, აბო]\n")
    assert run("check") == 0, capsys.readouterr().out
    capsys.readouterr()
    run("status", "xx")
    assert "Next: ask an expert to read a1-u01" in capsys.readouterr().out


def places(node):
    """The parts of the code where a rule for one language can hide."""
    if isinstance(node, ast.Compare):
        return [node.left, *node.comparators]
    if isinstance(node, ast.Dict):
        return node.keys
    if isinstance(node, ast.Subscript):
        return [node.slice]
    if isinstance(node, ast.MatchValue):
        return [node.value]
    if isinstance(node, ast.Call) and getattr(node.func, "attr", "") in {"get", "startswith", "endswith"}:
        return node.args
    return []


def test_the_program_has_no_rule_for_one_language():
    """The text `ko` in the help of a command is an example. The code itself never compares with a language."""
    codes = {"vi", "en", "zh", "ja", "ko", "fr", "de", "es", "vie", "eng", "cmn", "jpn"}
    names = re.compile(r"\b(Vietnamese|English|Chinese|Mandarin|Japanese|Korean|French|pinyin|kana|romaji)\b", re.I)
    found = []
    for path in SOURCE.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            for part in places(node):
                for x in ast.walk(part) if part else ():
                    text = x.value if isinstance(x, ast.Constant) and isinstance(x.value, str) else ""
                    if text in codes or names.search(text):
                        found.append(f"{path.name}:{x.lineno}: {text}")
    # Each language has a name in English, because the plan and the issues are in English.
    assert {f.rsplit(": ", 1)[1] for f in found} <= {"en"}, found
    assert all(f.startswith("new.py") for f in found), found
