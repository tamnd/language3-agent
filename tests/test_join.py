"""A pair is the join of two languages. No file has to exist for it."""

import json
import shutil

import pytest
from test_check import COURSES
from test_new import edit

from lhb import new
from lhb.__main__ import main
from lhb.data import Courses
from lhb.join import join, pairs


@pytest.fixture
def shared(tmp_path):
    """The small course with no files for the pair."""
    root = tmp_path / "courses"
    shutil.copytree(COURSES, root)
    shutil.rmtree(root / "pairs")
    return root


def test_a_pair_needs_no_files(shared):
    courses = Courses(shared)
    assert pairs(courses) == ["vi-from-en"]
    course = join(courses, "vi-from-en")
    assert course["missing"] == []
    assert course["title"] == "Vietnamese for English speakers"
    assert course["about"] == "You learn to speak with people in Vietnamese."
    unit = course["units"][0]
    assert unit["words"][2]["meanings"] == ["younger person", "you"]
    assert unit["sentences"][0]["meaning"] == "Tea, please."
    assert unit["questions"][0]["situation"] == "You are 29. The seller is 40. Order tea."
    assert unit["task"]["card"] == "Order one drink."
    assert course["rules"]["spaces"] == "syllables" and "letters" not in course["rules"]


def test_a_gloss_leaves_out_the_remark(shared):
    assert join(Courses(shared), "vi-from-en")["units"][0]["sentences"][0]["gloss"] == ["give", "younger person", "tea"]


def test_only_the_differences_of_the_two_languages(shared):
    """Both languages have the same value for `articles`, so the learner reads nothing about it."""
    course = join(Courses(shared), "vi-from-en")
    assert [(g["point"], g["yours"]) for g in course["grammar"]] == [
        ("asking-for-things", "You say the thing and then `please`.")]
    assert [(s["id"], s["hard"], s["text"]) for s in course["sounds"]] == [("vi.s.a-aa", True, "This vowel is short.")]
    edit(shared / "languages/en/language.yaml", ("has_sounds: []", "has_sounds: [short-a]"))
    assert join(Courses(shared), "vi-from-en")["sounds"][0]["hard"] is False


def test_a_name_in_brackets_is_in_the_language_of_the_learner(shared):
    edit(shared / "languages/vi/sounds.yaml", ("items: [a, â]", "items: ['[short]', â]"))
    course = join(Courses(shared), "vi-from-en")
    assert course["units"][0]["patterns"][0]["form"] == "cho + [who gets it] + [the thing]"
    assert (course["sounds"][0]["items"], course["sounds"][0]["named"]) == (["short sound", "â"], [True, False])
    edit(shared / "languages/en/texts/points.yaml", ("thing: the thing, ", ""))
    course = join(Courses(shared), "vi-from-en")
    assert course["units"][0]["patterns"][0]["form"] == "cho + [who gets it] + [thing]"
    assert "terms: thing" in course["missing"]


def test_the_state_is_the_lower_state(shared):
    assert join(Courses(shared), "vi-from-en")["units"][0]["state"] == "checked"
    edit(shared / "languages/en/texts/topics/order-food.yaml", ("state: checked", "state: draft"))
    assert join(Courses(shared), "vi-from-en")["units"][0]["state"] == "draft"


def test_a_text_for_one_pair_stands_in_the_place_of_the_shared_text():
    course = join(Courses(COURSES), "vi-from-en")
    unit = course["units"][0]
    assert course["sounds"][0]["text"] == "English has no short vowel like this one."
    assert unit["words"][0]["meanings"] == ["green tea"]
    assert unit["sentences"][0]["gloss"] == ["give", "me", "tea"]
    assert unit["contrast"][0]["say"] == "Cho em trà."
    assert unit["questions"][0]["lines"][-1] == {
        "kind": "mistake", "note": None, "text": "You put the thing first.", "answers": ["Trà cho em"]}


def test_one_more_language_of_learners_opens_all_courses(shared, capsys):
    """The texts are written one time, and not one time for each course."""
    new.language(shared, "xx", "X", "Testish", "qaa")
    new.texts(shared, "xx")
    courses = Courses(shared)
    assert pairs(courses) == ["vi-from-en", "vi-from-xx"]
    missing = join(courses, "vi-from-xx")["missing"]
    assert "ideas: tea" in missing and "notes: you-give" in missing
    root = ["--root", str(shared), "join"]
    assert main([*root, "vi-from-xx"]) == 0
    assert main([*root, "--complete", "vi-from-xx"]) == 1
    assert main([*root, "--complete", "vi-from-en"]) == 0


def test_command(shared, tmp_path, capsys):
    assert main(["--root", str(shared), "join", "--out", str(tmp_path / "out")]) == 0
    assert "vi-from-en: 1 units, 0 texts missing" in capsys.readouterr().out
    assert json.loads((tmp_path / "out/vi-from-en.json").read_text(encoding="utf-8"))["pair"] == "vi-from-en"
    for pair, message in (("vi-from-vi", "is the language that the learner speaks"), ("ko-from-en", "does not exist"),
                          ("en-from-vi", "run `lhb new texts vi`")):
        assert main(["--root", str(shared), "join", pair]) == 2
        assert message in capsys.readouterr().err
    edit(shared / "languages/vi/language.yaml", ("code: vi", "code: vo"))
    assert main(["--root", str(shared), "join"]) == 1


def test_no_is_a_word_and_a_code(shared):
    """YAML 1.1 reads the two letters as `false`. Norwegian has the code `no`, and `no` is a common word."""
    edit(shared / "core/topics/order-food.yaml", ("{tea: tea,", "{no: no, tea: tea,"))
    edit(shared / "languages/en/texts/topics/order-food.yaml", ("{tea: tea,", "{no: no, tea: tea,"))
    edit(shared / "languages/vi/units/a1-u03.yaml", ("means: [tea]", "means: [no]"))
    assert join(Courses(shared), "vi-from-en")["units"][0]["words"][0]["meanings"] == ["no"]
