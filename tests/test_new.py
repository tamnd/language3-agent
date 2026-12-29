"""The commands that make a new language, a new topic, new texts and a new unit."""

import pytest

from lhb import new
from lhb.__main__ import main
from lhb.check import check
from lhb.data import Courses


def edit(path, *changes):
    text = path.read_text(encoding="utf-8")
    for old, value in changes:
        assert old in text, old
        text = text.replace(old, value, 1)
    path.write_text(text, encoding="utf-8")


def test_a_second_run_changes_no_text_of_a_person(root):
    def run():
        return (new.language(root, "xx", "X", "Testish", "qaa") + new.topic(root, "greet") + new.texts(root, "en")
                + new.unit(root, "xx", "a1-u01"))

    assert len(run()) == 10
    core, texts = root / "core/topics/greet.yaml", root / "languages/en/texts/topics/greet.yaml"
    edit(core, ("ideas: {}", "ideas:\n  apple: an apple"))
    assert run() == ["added    languages/en/texts/topics/greet.yaml: 1 texts to write"]
    edit(texts, ('apple: ""  # an apple', "apple: apple  # checked by me"))
    before = {p: p.read_text(encoding="utf-8") for p in root.rglob("*.yaml")}
    assert run() == []
    assert {p: p.read_text(encoding="utf-8") for p in root.rglob("*.yaml")} == before
    edit(core, ("apple: an apple", "apple: an apple\n  pear: a pear"))
    assert run() == ["added    languages/en/texts/topics/greet.yaml: 1 texts to write"]
    assert texts.read_text(encoding="utf-8") == before[texts].replace(
        "# checked by me\n", '# checked by me\n  pear: ""  # a pear\n')


@pytest.mark.parametrize(("args", "message"), [
    (["new", "language", "Korean"], "is not a code"),
    (["new", "language", "ko"], "a new language needs --name, --english, --iso"),
    (["new", "texts", "ko"], "languages/ko does not exist"),
    (["new", "topic", "Order food"], "is not a name of a topic"),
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
    assert next_step() == "run `lhb new unit xx a1-u01`"
    new.unit(root, "xx", "a1-u01")
    assert next_step().startswith("write the words, the patterns, the sentences and the questions")
    edit(folder / "units/a1-u01.yaml", ("state: draft", "state: open"))
    assert next_step() == "run `lhb check xx` and correct the errors"


def test_a_new_language_lists_the_points_of_grammar(root, capsys):
    core = root / "core/points.yaml"
    new.topic(root, "greet")
    points = "\n  {}: {{about: The place of a verb., values: {{first: It is first., last: It is last.}}}}"
    edit(core, ("grammar: {}", "grammar:" + points.format("verb-place")))
    assert new.language(root, "xx", "X", "Testish", "qaa")[1] == (
        "added    languages/xx/language.yaml: 1 values to choose")
    file = root / "languages/xx/language.yaml"
    assert '  verb-place: "?"  # The place of a verb. first, last\n' in file.read_text(encoding="utf-8")
    [note] = [p for p in check(Courses(root)) if p.where == "languages/xx/language.yaml"]
    assert (note.level, note.text) == ("note", "some points have `?` and no value")
    edit(file, ('verb-place: "?"', "verb-place: last"), ('main: "?"', "main: Test Town"))
    # A later point of the core comes into the file with the same command, and the chosen value stays.
    edit(core, ("grammar:", "grammar:" + points.format("noun-place")))
    new.language(root, "xx")
    text = file.read_text(encoding="utf-8")
    assert "verb-place: last" in text and 'noun-place: "?"' in text
    assert main(["--root", str(root), "status", "xx"]) == 0
    assert "Next: write `grammar` in languages/xx/language.yaml" in capsys.readouterr().out
    edit(file, ("state: draft", "state: checked"))
    assert "error" in {p.level for p in check(Courses(root)) if p.where == "languages/xx/language.yaml"}
