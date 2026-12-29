"""The commands that make a new language, a new pair and a new unit."""

import pytest
import yaml

from lhb import new
from lhb.__main__ import main


def edit(path, *changes):
    text = path.read_text(encoding="utf-8")
    for old, value in changes:
        assert old in text, old
        text = text.replace(old, value, 1)
    path.write_text(text, encoding="utf-8")


@pytest.fixture
def root(tmp_path):
    """A folder with one source language and nothing else."""
    new.language(tmp_path, "en", "English", "English", "eng", "Latn")
    return tmp_path


def test_a_second_run_changes_no_text_of_a_person(root):
    new.language(root, "xx", "X", "Testish", "qaa")
    edit(root / "languages/xx/plan.yaml", ('can_do: "?"', "can_do: greet  a person"))
    new.pair(root, "xx-from-en")
    new.unit(root, "xx", "a1-u01")
    unit, pair = root / "languages/xx/units/a1-u01.yaml", root / "pairs/xx-from-en/units/a1-u01.yaml"
    edit(unit, ("words: []", "words:\n  - {id: xx.w.a, text: a, kind: noun}"))
    new.unit(root, "xx", "a1-u01")
    edit(pair, ('xx.w.a: ""  # a', "xx.w.a: apple  # checked by me"))
    before = {p: p.read_text(encoding="utf-8") for p in root.rglob("*.yaml")}
    assert new.language(root, "xx") + new.pair(root, "xx-from-en") + new.unit(root, "xx", "a1-u01") == []
    assert {p: p.read_text(encoding="utf-8") for p in root.rglob("*.yaml")} == before
    edit(unit, ("kind: noun}", "kind: noun}\n  - {id: xx.w.b, text: b, kind: noun}"))
    assert new.unit(root, "xx", "a1-u01") == ["added    pairs/xx-from-en/units/a1-u01.yaml: 1 records to write"]
    text = pair.read_text(encoding="utf-8")
    assert text == before[pair].replace("# checked by me\n", '# checked by me\n  xx.w.b: ""  # b\n')


def test_the_title_comes_from_the_language_of_the_learner(root):
    new.language(root, "yy", "Y", "Yish", "qab")
    edit(root / "languages/yy/language.yaml", ("en: \"Yish\"}", "en: Yish, en-x: Y}"),
         ("state: draft", 'course: {title: "{language} yo", about: "{language} ya"}\nstate: draft'))
    new.pair(root, "en-from-yy")
    course = yaml.safe_load((root / "pairs/en-from-yy/course.yaml").read_text(encoding="utf-8"))
    assert (course["title"], course["about"]) == ("English yo", "English ya")


@pytest.mark.parametrize(("args", "message"), [
    (["new", "language", "Korean"], "is not a code"),
    (["new", "language", "ko"], "a new language needs --name, --english, --iso"),
    (["new", "pair", "ko"], "is not a pair"),
    (["new", "pair", "ko-from-en"], "languages/ko does not exist"),
    (["new", "unit", "en", "a1-u77"], "add it to the plan first"),
])
def test_messages(root, capsys, args, message):
    assert main(["--root", str(root), *args]) == 2
    assert message in capsys.readouterr().err


def test_a_file_with_an_error_gives_one_line(root, capsys):
    (root / "languages/en/plan.yaml").write_text("units: [{id: a1-u01, can_do: [}]", encoding="utf-8")
    assert main(["--root", str(root), "new", "unit", "en", "a1-u01"]) == 2
    assert "is not correct YAML" in capsys.readouterr().err


def test_status_gives_the_next_step(root, capsys):
    def next_step():
        assert main(["--root", str(root), "status", "xx"]) == 0
        return capsys.readouterr().out.split("Next: ")[1].strip()

    folder = root / "languages/xx"
    new.language(root, "xx", "X", "Testish", "qaa")
    assert next_step() == "write `varieties` in languages/xx/language.yaml in the place of `?`"
    edit(folder / "language.yaml", ('main: "?"', "main: Test Town"))
    assert next_step().startswith("add the sounds")
    edit(folder / "sounds.yaml", ("[]", "[{id: xx.s.a-b, kind: vowel, items: [a, b], examples: [[a, b]]}]"))
    assert next_step().startswith("write what a learner can do")
    edit(folder / "plan.yaml", ('can_do: "?"', "can_do: greet a person"))
    assert next_step() == "run `lhb new pair xx-from-en`, or another pair"
    new.pair(root, "xx-from-en")
    assert next_step() == "run `lhb new unit xx a1-u01`"
    new.unit(root, "xx", "a1-u01")
    assert next_step().startswith("write the words, the patterns and the sentences")
