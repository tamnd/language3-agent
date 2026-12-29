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
    (COURSE, "vi.s.a-aa", "vi.s.a-oo", "the sound is not in languages/vi/sounds.yaml"),
    (COURSE, "pair: vi-from-en", "pair: vi-from-fr", "the pair is vi-from-fr"),
    (PAIR, "  vi.w.tra: tea\n", "", "`vi.w.tra` has no meaning here"),
    (PAIR, "vi.w.tra: tea", "vi.w.tra: ''", "the text is empty"),
    (PAIR, "vi.w.tra: tea", "vi.w.tra: tea\n  vi.w.sua: milk", "the record is not in languages/vi"),
    (PAIR, "state: checked", "state: read\nreaders: [A 2027-01-01]", "is only `checked`"),
    (PAIR, "gloss: [give, younger person, tea]", "gloss: [give, tea]", "the gloss has 2 parts for 3 words"),
    (PAIR, 'meaning: "Tea, please."', "meaning: Cho em trà", "is the text of the target language"),
    (PAIR, "This says that you give the tea.", "这句话的意思是你给茶。", "this text has other letters"),
    (LANGUAGE, "fold: NFC", "evidence_needed: true\nfold: NFC", "the word has no `evidence`"),
    (PAIR, "This says that you give the tea.", "Bạn không cho người này một trà", "the text looks like `vi`"),
    (PAIR, "[ạ]", "[ạ", "`[` has no partner"),
    (PAIR, "{I-polite-vi}", "{I-polite}", "no shared set `I-polite`"),
    (PAIR, ":: older-seller", ":: other", "the note `other` does not exist"),
    (PAIR, ":: you-give", "", "needs a note"),
    (PAIR, "! Em cho trà", "! Cho em trà", "it is also a known mistake"),
    (PAIR, "right: [Cho em trà,", "right: [Cho anh trà,", "the answers do not accept it"),
    (PAIR, "wrong: [Em cho trà,", "wrong: ['Cho em, trà!',", "the answers accept it"),
    (PAIR, "of: vi-a1-u03-s01", "of: vi-a1-u03-s02", "do not accept the model sentence"),
])
def test_finds(copy, file, old, new, message):
    path = copy / file
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    found = errors(copy)
    assert any(message in e for e in found), found


def test_a_draft_pair_can_have_empty_texts(copy):
    path = copy / PAIR
    text = path.read_text(encoding="utf-8").replace("state: checked", "state: draft")
    path.write_text(text.replace("vi.w.tra: tea", "vi.w.tra: ''"), encoding="utf-8")
    assert errors(copy) == []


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
    (copy / COURSE).unlink()
    assert main(["--root", str(copy), "check", "--quiet"]) == 1
    assert "run `lhb new pair vi-from-en`" in capsys.readouterr().out
