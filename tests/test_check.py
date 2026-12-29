"""Each check finds the mistake that it is made for, in a copy of a small course that has no mistakes."""

import pathlib
import shutil

import pytest

from lhb.__main__ import main
from lhb.check import check
from lhb.data import Courses

COURSES = pathlib.Path(__file__).parent / "courses"
LANGUAGE, SOUNDS = "languages/vi/language.yaml", "languages/vi/sounds.yaml"
UNIT, PAIR = "languages/vi/units/a1-u03.yaml", "pairs/vi-from-en/units/a1-u03.yaml"
COURSE = "pairs/vi-from-en/course.yaml"
TOPIC, POINTS = "core/topics/order-food.yaml", "core/points.yaml"
TEXTS = "languages/en/texts/topics/order-food.yaml"
NOTES, TITLE = "languages/en/texts/points.yaml", "languages/en/texts/course.yaml"


@pytest.fixture
def copy(tmp_path):
    return pathlib.Path(shutil.copytree(COURSES, tmp_path / "courses"))


def errors(root, only=()):
    return [str(p) for p in check(Courses(root), only) if p.level == "error"]


def test_the_small_course_has_no_errors(copy):
    assert errors(copy) == []


@pytest.mark.parametrize(("file", "old", "new", "message"), [
    (LANGUAGE, "fold: NFC", "fold: NFC\nfold: NFC", "the key `fold` is there two times"),
    (LANGUAGE, "fold: NFC", "fold: XYZ", "fold: 'XYZ' is not one of"),
    (LANGUAGE, "code: vi", "code: vo", "the code is vo and the folder is vi"),
    (SOUNDS, "[cam, câm]", "[cam, cẫw]", "`w` U+0077"),
    (UNIT, "unit: a1-u03", "unit: a1-u04", "the unit is a1-u04 and the file is a1-u03.yaml"),
    (UNIT, "state: checked", "state: read", "`readers` has no name"),
    (UNIT, "Cho em trà.", "Cho em tr\u0061\u0300.", "NFC"),
    (UNIT, "[cho, em, trà]", "[cho, trà]", "does not give the text"),
    (UNIT, "text: trà, kind: noun", "text: trá, kind: noun", "no unit teaches the word `trà`"),
    (UNIT, "unit: a1-u01", "unit: a1-u09", "the word belongs to the later unit a1-u09"),
    (UNIT, "id: vi.w.cam-on", "id: vi.w.tra", "the id is also in"),
    (UNIT, "id: vi.w.cam-on", "id: vi.w.old", "retired.csv"),
    (UNIT, "id: vi.w.cam-on", "id: en.w.cam-on", "starts with `vi`"),
    (UNIT, "text: cảm ơn, kind: phrase", "text: cảm ơn, kind: phrase, forms: [trà]", "choose one in `uses`"),
    (UNIT, "text: trà, kind: noun", "text: trà, kind: noun, readings: {kana: a}", "has no reading `kana`"),
    (UNIT, "text: trà, kind: noun", "text: trà, kind: noun, source: 'x:1', licence: CC-BY-SA-4.0", "share-alike"),
    (UNIT, "who: minh", "who: lan", "`lan` is not one of the people"),
    (UNIT, "examples: [vi-a1-u03-s01]", "examples: [vi-a1-u03-s09]", "a sentence that does not exist"),
    (UNIT, "sound: vi.s.a-aa", "sound: vi.s.o-oo", "the sound is not in sounds.yaml"),
    (UNIT, "task:\n  model: [[vi-a1-u03-s01, vi-a1-u03-s02]]\n", "", "the unit has no task"),
    (UNIT, "means: [tea]", "means: [teaa]", "core/ has no `teaa` in `ideas`: is it `tea`?"),
    (UNIT, "text: trà, kind: noun, means: [tea]", "text: trà, kind: noun", "the word has no `means`"),
    (UNIT, "says: tea-please, ", "", "the sentence has no `says`"),
    (UNIT, "says: tea-please", "says: two-coffees", "in `messages`: add it to core/ first"),
    (UNIT, "    point: asking-for-things\n", "", "the pattern has no `point`"),
    (UNIT, "point: asking-for-things", "point: asking-for-thing", "has no point `asking-for-thing`"),
    (UNIT, "topic: order-food", "topic: order-foot", "run `lhb new topic order-foot`"),
    (UNIT, "topic: order-food\n", "", "the unit has no `topic`"),
    (LANGUAGE, "asking-for-things: give-me, ", "", "has no value for `asking-for-things`"),
    (LANGUAGE, "articles: none", "articles: two-forms", "has no value `two-forms` for `articles`"),
    (LANGUAGE, "has_sounds: []", "has_sounds: [short-b]", "is it `short-a`?"),
    (SOUNDS, "point: short-a", "point: short-b", "is it `short-a`?"),
    (SOUNDS, "items: [a, â]", "items: [a, '[shortt]']", "core/ has no `shortt` in `terms`: is it `short`?"),
    (UNIT, "+ [thing]", "+ [things]", "core/ has no `things` in `terms`: is it `thing`?"),
    (TOPIC, "topic: order-food", "topic: order-foot", "the file is order-food.yaml"),
    (TEXTS, "tea: tea,", "tea: tea, coffee: coffee,", "core/ has no `coffee` in `ideas` of order-food"),
    (TEXTS, "tea: tea,", "tea: '',", "the text is empty"),
    (TEXTS, "topic: order-food", "topic: order-foot", "core/topics/ needs it"),
    (TITLE, "names: {", "names: {ko: Korean, ", "languages/ko does not exist"),
    (NOTES, "This says that you give the thing.", "这句话的意思是你给茶。", "this text has other letters"),
    (NOTES, "This says that you give the thing.", "Bạn không cho người này một trà", "the text looks like `vi`"),
    (LANGUAGE, "fold: NFC", "evidence_needed: true\nfold: NFC", "the word has no `evidence`"),
    (UNIT, "id: vi-a1-u03-q01", "id: vi-a1-u04-q01", "starts with vi-a1-u03-"),
    (UNIT, "asks: tea-from-older-seller", "asks: tea-from-seller", "is it `tea-from-older-seller`?"),
    (UNIT, "[ạ]", "[ạ", "`[` has no partner"),
    (UNIT, "{I-polite-vi}", "{I-polite}", "no shared set `I-polite`"),
    (UNIT, ":: older-seller", ":: other", "core/ has no `other` in `notes`"),
    (UNIT, ":: you-give", "", "needs a note"),
    (UNIT, "! Em cho trà", "! Cho em trà", "it is also a known mistake"),
    (UNIT, "right: [Cho em trà,", "right: [Cho anh trà,", "the answers do not accept it"),
    (UNIT, "wrong: [Em cho trà,", "wrong: ['Cho em, trà!',", "the answers accept it"),
    (UNIT, "of: vi-a1-u03-s01", "of: vi-a1-u03-s02", "do not accept the model sentence"),
    (UNIT, "of: vi-a1-u03-s01", "of: vi-a1-u03-s07", "the sentence `vi-a1-u03-s07` does not exist"),
    (COURSE, "vi.s.a-aa", "vi.s.a-oo", "the sound is not in languages/vi/sounds.yaml"),
    (COURSE, "pair: vi-from-en", "pair: vi-from-fr", "the pair is vi-from-fr"),
    (PAIR, "vi.w.tra: green tea", "vi.w.tra: ''", "the text is empty"),
    (PAIR, "vi.w.tra: green tea", "vi.w.sua: milk", "the record is not in languages/vi"),
    (PAIR, "gloss: [give, me, tea]", "gloss: [give, tea]", "the gloss has 2 parts for 3 words"),
    (PAIR, "  vi-a1-u03-q01:", "  vi-a1-u03-q02:", "the question is not in languages/vi"),
    (PAIR, 'answer: "Trà cho em"', 'answer: "Cho em trà"', "it is also a known mistake"),
])
def test_finds(copy, file, old, new, message):
    path = copy / file
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    found = errors(copy)
    assert any(message in e for e in found), found


def change(path, old, new):
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def notes(root):
    return [str(p) for p in check(Courses(root)) if p.level == "note"]


def test_a_single_letter_in_brackets_needs_no_text(copy):
    change(copy / UNIT, "+ [thing]", "+ [A]")
    assert errors(copy) == []


def test_a_draft_can_have_empty_texts(copy):
    change(copy / TEXTS, "state: checked", "state: draft")
    change(copy / TEXTS, "tea: tea,", "tea: '',")
    assert errors(copy) == []
    assert any("1 texts are missing: tea. Run `lhb new texts en`" in n for n in notes(copy))


def test_a_draft_unit_can_wait_for_its_ideas(copy):
    change(copy / UNIT, "state: checked", "state: draft")
    change(copy / UNIT, ", means: [tea]", "")
    assert errors(copy) == []
    assert any("the word has no `means`" in n for n in notes(copy))


def test_a_broken_core_gives_one_error(copy):
    change(copy / TOPIC, "can_do:", "cando:")
    assert len(errors(copy)) == 1


def test_an_idea_has_one_place(copy):
    text = (copy / TOPIC).read_text(encoding="utf-8")
    (copy / "core/topics/shopping.yaml").write_text(text.replace("order-food", "shopping"), encoding="utf-8")
    assert any("ideas: the id is also in the topic order-food" in e for e in errors(copy))


def test_limits(copy):
    path = copy / UNIT
    text = path.read_text(encoding="utf-8")
    words = "".join(f"  - {{id: vi.w.x-{i}, text: tê{'u' * i}, kind: noun}}\n" for i in range(35))
    path.write_text(text.replace("patterns:\n", words + "patterns:\n", 1), encoding="utf-8")
    assert any("38 new words, and the limit is 35" in e for e in errors(copy))


def test_command(copy, capsys):
    assert main(["--root", str(copy), "check", "vi-from-en"]) == 0
    assert "0 errors" in capsys.readouterr().out
    assert main(["--root", str(copy), "check", "xx"]) == 2
    (copy / LANGUAGE).unlink()
    assert main(["--root", str(copy), "check", "--quiet"]) == 1
    assert "run `lhb new language vi`" in capsys.readouterr().out


def test_a_language_can_have_its_own_licence(copy):
    file, unit = copy / LANGUAGE, copy / UNIT
    file.write_text(file.read_text() + "licence: CC-BY-SA-4.0\n")
    assert any("needs the file languages/vi/LICENSE" in e for e in errors(copy))
    (copy / "languages/vi/LICENSE").write_text("Our own text has the licence CC BY-SA 4.0.\n")
    more = "text: trà, kind: noun, source: 'x:1', credit: A person, licence: CC-BY-SA-"
    unit.write_text(unit.read_text().replace("text: trà, kind: noun", more + "4.0"))
    assert errors(copy) == []
    unit.write_text(unit.read_text().replace("BY-SA-4.0", "BY-SA-3.0"))
    assert any("share-alike" in e for e in errors(copy))
