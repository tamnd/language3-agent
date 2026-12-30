"""The scripts of tools/checks: each finds a planted fault, and says nothing about a good file."""

import pathlib
import shutil
import sys

import pytest
import yaml

ROOT = pathlib.Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "tools/checks"))

import font_letters  # noqa: E402
import latin_stress  # noqa: E402
import shared_messages  # noqa: E402
import word_budget  # noqa: E402

LESSON = """---
unit: 1
---
# One word

One short text.

::: first
*Chào anh.*
:::

::: recall
How do you say thanks? | Cảm ơn.
:::

::: mistake
no: Chào tôi.
yes: Chào anh.
why: You greet the other person.
:::

::: exercise 1
Choose.
1. Chào ___.
= 1. anh. One two three four five six seven eight nine ten eleven twelve.
:::

::: sources
{long}
:::
"""


def test_a_short_lesson_is_good_and_its_sources_do_not_count():
    total, most, found = word_budget.check(LESSON.replace("{long}", "word " * 2000))
    assert (total, most, found) == (39, 1100, [])


@pytest.mark.parametrize(("old", "new", "line", "text"), [
    ("One short text.", "word " * 26, 6, "the paragraph has 26 words, and the limit is 25"),
    ("*Chào anh.*", "word " * 26, 8, "`first` has 26 words, and the limit is 25"),
    ("How do you say thanks?", "word " * 11, 13, "the question has 11 words, and the limit is 10"),
    ("You greet the other person.", "word " * 11, 19, "the reason has 11 words, and the limit is 10"),
    ("Choose.", "word " * 11, 23, "the instruction has 11 words, and the limit is 10"),
])
def test_a_part_that_is_too_long_has_its_line(old, new, line, text):
    assert word_budget.check(LESSON.replace(old, new))[2] == [(line, text)]


def test_the_limit_of_the_unit_and_of_all_prose():
    many = LESSON.replace("One short text.", "\n\n".join(["word " * 20] * 60))
    messages = [m for _, m in word_budget.check(many)[2]]
    assert messages == ["the text outside of the blocks has 1200 words, and the limit is 150",
                        "the unit has 1236 words, and the limit is 1100"]


@pytest.mark.parametrize(("path", "learner"), [
    ("books/en/vi/a1/01.md", "vi"), ("books/en/zh/b1-2/01.md", "zh"), ("books/sjn/vi/f1/01.md", "vi"),
    ("languages/en/vi/01-final-sounds.md", "vi"), ("books/en/vi/01.md", "vi")])
def test_the_folder_says_who_learns(tmp_path, path, learner):
    assert word_budget.learner_of(tmp_path / path) == learner


def test_the_words_of_each_learner():
    assert word_budget.words("{日本|にほん} is [a place](https://example.org/one-two).") == 4
    assert word_budget.words("don't stop") == 2
    assert word_budget.words("你好，我是越南人。Xin chào", "zh") == 7
    assert not word_budget.check(LESSON.replace("One short text.", "từ " * 32), "vi")[2]
    assert word_budget.check(LESSON.replace("One short text.", "từ " * 33), "vi")[2]


def test_the_folder_of_a_lesson_says_who_learns(tmp_path, capsys):
    for learner in ("en", "vi"):
        (tmp_path / learner).mkdir()
        (tmp_path / learner / "01.md").write_text(LESSON.replace("One short text.", "từ " * 30), encoding="utf-8")
    assert word_budget.main([str(tmp_path / "vi/01.md")]) == 0
    assert "of 1430 words" in capsys.readouterr().out
    assert word_budget.main([str(tmp_path / "en/01.md")]) == 1
    assert "01.md:6: the paragraph has 30 words" in capsys.readouterr().out


@pytest.mark.parametrize("right", [
    "a-MĪ-cus", "TA-bu-la", "TE-ne-brae", "pu-EL-la", "ME-di-cus", "ac-CI-pe-re", "in-tel-LĒ-xit", "QUI-a", "LIN-gua",
    "MA-ior", "com-PLE-xus", "IŪS-tus", "phi-lo-SO-phi-a", "VO-lu-cris", "pe-CŪ-ni-a", "po-Ē-ta",
    "RO-sa", "EST", "con-JUN-gō"])
def test_the_strong_syllable(right):
    assert latin_stress.show(right.replace("-", "").lower()) == right


def test_the_divided_words_of_a_chapter(tmp_path, capsys):
    page = tmp_path / "03.md"

    def spans(*words):
        page.write_text("\n".join(f'The word <span lang="la">{w}</span>.' for w in words), encoding="utf-8")
        return latin_stress.main(["--check", str(page)])

    assert spans("a-**MĪ**-cus", "TA-bu-la".lower(), "cā-se-**US**-que", "amīcus et puella", "-que") == 0
    assert not capsys.readouterr().out
    assert spans("**A**-mī-cus", "a-**MĪC**-us", "ta-bul-a") == 1
    out = capsys.readouterr().out.splitlines()
    assert [x.split(": ")[1] for x in out] == ["**A**-mī-cus", "a-**MĪC**-us", "ta-bul-a"]
    assert out[0].endswith("the rule gives a-MĪ-cus")


def test_a_word_without_a_vowel_is_an_error(capsys):
    with pytest.raises(SystemExit):
        latin_stress.main(["st"])
    assert "st has no vowel" in capsys.readouterr().err


def test_the_letters_that_a_font_does_not_have():
    letters = font_letters.wanted(["eo", "ipa"], "Ĉu ne?\n")
    assert "Ĝ" in letters["eo"] and "Ə" not in letters["ipa"] and letters["text"] == set("Ĉune?")
    everything = {ord(c) for chars in letters.values() for c in chars}
    assert font_letters.missing(everything, letters) == {}
    assert font_letters.missing(everything - {ord("ŭ"), ord("Ĉ")}, letters) == {"eo": "Ĉŭ", "text": "Ĉ"}


def test_the_messages_that_the_languages_share(tmp_path, capsys):
    root = tmp_path / "courses"
    shutil.copytree(ROOT / "tests/courses", root)
    assert shared_messages.main(["order-food", "--courses", str(root)]) == 0
    out = capsys.readouterr().out
    assert "* " in out and "vi-a1-u03-s01: " in out and "the same text" not in out
    assert shared_messages.main(["nothing", "--courses", str(root)]) == 1
    assert "order-food" in capsys.readouterr().err
    path = root / "languages/en/texts/topics/order-food.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    first, second, *_ = data["messages"]
    data["messages"][second] = data["messages"][first]
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    shared_messages.main(["order-food", "--courses", str(root)])
    assert f"the same text in en: {', '.join(sorted((first, second)))}: " in capsys.readouterr().out
