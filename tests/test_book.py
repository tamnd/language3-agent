"""Books as EPUB and PDF. The language of the test does not exist, and its words have readings."""

import functools
import io
import json
import xml.etree.ElementTree as ET
import zipfile

import pytest

from lhb import book, epub, pdf
from lhb.__main__ import main
from lhb.book import BookError, el
from lhb.data import Courses, load

LANGUAGE = {"schema": 1, "iso639_3": "und", "script": "Latn", "direction": "ltr", "spaces": "words", "fold": "NFC",
            "letters": {"chars": "abcdefghijklmnopqrstuvwxyz'"}, "case": "ignore", "typo_from": 0,
            "varieties": {"main": "Main"}, "state": "checked", "common": []}
TOPIC = {"schema": 1, "topic": "greet"}
FILES = {
    "core/points": {"schema": 1, "grammar": {"order": {"about": "The verb", "values": {"last": "a", "middle": "b"}}},
                    "sounds": {"long": "Long vowels"}, "notes": {}, "terms": {"thing": "A thing", "two": "Two"}},
    "core/topics/greet": {**TOPIC, "can_do": "greet", "ideas": {"sun": "sun", "see": "see"},
                          "messages": {"hello": "A greeting"}, "situations": {"meet": "Meet"},
                          "task": {"card": "Greet.", "goals": ["Greet.", "Answer."], "partner": "Greet."}},
    "languages/en/language": {**LANGUAGE, "code": "en", "name": {"own": "English", "en": "English"},
                              "grammar": {"order": "middle"}},
    "languages/en/texts/course": {"schema": 1, "state": "checked", "title": "{language} for you", "about": "Speak.",
                                  "names": {"qaa": "Moonish"}, "readings": {"moon": "moon sign"}},
    "languages/en/texts/points": {"schema": 1, "state": "checked", "titles": {"order": "The place of the verb"},
                                  "grammar": {"order.last": "It is last.", "order.middle": "It is in the middle."},
                                  "sounds": {"long": "Say `ulu` for a long time."}, "notes": {},
                                  "terms": {"thing": "what you see", "two": "two beats"}},
    "languages/en/texts/topics/greet": {
        **TOPIC, "state": "checked", "can_do": "I can greet.", "ideas": {"sun": "sun; day"},
        "messages": {"hello": "I see the <sun> & #you."}, "situations": {"meet": "You meet Tolo."},
        "task": {"card": "Greet a person.", "goals": ["You greeted.", "You answered."], "partner": "Answer."}},
    "languages/qaa/language": {**LANGUAGE, "code": "qaa", "name": {"own": "Lunu", "en": "Moonish"},
                               "grammar": {"order": "last"}, "readings": {"moon": {"accept_until": "a1-u09"}}},
    "languages/qaa/plan": {"schema": 1, "state": "draft", "people": {"tolo": {"name": "Tolo", "age": 9, "voice": "m"}},
                           "units": [{"id": "a1-u01", "can_do": "greet", "topic": "greet"}]},
    "languages/qaa/sounds": {"schema": 1, "state": "draft", "contrasts": [
        {"id": "qaa.s.u", "kind": "vowel", "items": ["u", "[two]"], "examples": [["ulu", "uulu"]], "point": "long"}]},
    "languages/qaa/units/a1-u01": {
        "schema": 1, "unit": "a1-u01", "topic": "greet", "state": "draft",
        "words": [{"id": "qaa.w.ulu", "text": "ulu", "kind": "noun", "means": ["sun"], "readings": {"moon": "olu"}},
                  {"id": "qaa.w.mi", "text": "mi", "kind": "verb", "means": ["see"], "readings": {"moon": "mi"}}],
        "patterns": [{"id": "qaa.p.see", "form": "[thing] + mi", "point": "order", "examples": ["qaa-a1-u01-s01"]}],
        "sentences": [{"id": "qaa-a1-u01-s01", "who": "tolo", "text": "Ulu, mi!", "words": ["ulu", "mi"],
                       "says": "hello", "readings": {"moon": ["olu", "mi"]}}],
        "scene": {"lines": ["qaa-a1-u01-s01"]}, "sound": "qaa.s.u", "task": {"model": [["qaa-a1-u01-s01"]]},
        "questions": [{"id": "qaa-a1-u01-q01", "asks": "meet", "of": "qaa-a1-u01-s01", "answers": ["Ulu mi"],
                       "right": ["ulu mi", "Ulu mi", "Ulu mi!"], "wrong": ["mi", "ulu", "mi ulu"]}]},
}


@pytest.fixture
def root(tmp_path):
    for name, data in FILES.items():
        path = tmp_path / "root" / f"{name}.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data))
    return tmp_path / "root"


@pytest.fixture
def text(tmp_path):
    folder = tmp_path / "text"
    folder.mkdir()
    (folder / "book.yaml").write_text("{state: draft, language: en, name: moon, title: The moon, licence: CC BY}")
    (folder / "01-start.md").write_text('# Start\n\nSay <span lang="qaa">ulu</span> *now*. [Read](https://a.example/).\n')
    (folder / "02-next.md").write_text("# Next\n\n- One `x`\n- Two\n\n| A | B |\n| - | - |\n| 1 | 2 |\n\n> **Q**.\n")
    return folder


def pages(made, tmp_path, cover=None):
    """The parts of an EPUB as text."""
    epub.write(made, tmp_path / "x.epub", cover)
    with zipfile.ZipFile(tmp_path / "x.epub") as z:
        return {n: z.read(n).decode() for n in z.namelist() if not n.endswith(".png")}


def tags(node, tag):
    if not isinstance(node, book.Node):
        return []
    return [node] * (node.tag == tag) + [x for c in node.children for x in tags(c, tag)]


@pytest.mark.parametrize("word, reading, shown", [
    ("ulu", None, ["ulu"]), ("ulu", "ulu", ["ulu"]), ("abXc", "abyyc", ["ab", ("X", "yy"), "c"]),
    ("X", "yyy", [("X", "yyy")]), ("aXa", "ayya", ["a", ("X", "yy"), "a"]), ("XY", "yz", [("XY", "yz")])])
def test_a_reading_stands_only_above_the_letters_that_need_it(word, reading, shown):
    got = [x if isinstance(x, str) else (x.children[0], x.children[1].children[0]) for x in book.ruby(word, reading)]
    assert got == shown


def test_the_book_of_a_pair(root, tmp_path):
    made = book.make(Courses(root), "qaa-from-en")
    assert (made.title, made.language, made.state, made.missing) == ("Moonish for you", "en", "draft", 1)
    assert [epub.plain(c.children[0]) for c in made.chapters] == [
        "Sounds to practise", "Your language and this language", "A1, Unit 1: I can greet.", "Key"]
    parts = pages(made, tmp_path)
    unit = parts["EPUB/c003.xhtml"]
    assert '<span lang="qaa" xml:lang="qaa"><ruby>U<rt>o</rt></ruby>lu, mi!</span>' in unit
    assert "I see the &lt;sun&gt; &amp; #you." in unit
    assert "<strong>Your language: </strong>It is in the middle." in unit
    assert "lu, mi!" in parts["EPUB/c004.xhtml"]


def test_the_state_is_at_the_front(root, text, tmp_path):
    made = book.make(Courses(root), "qaa-from-en", text)
    title = pages(made, tmp_path)["EPUB/title.xhtml"]
    assert "Draft. No person who speaks the language has read this book." in title
    assert "Texts that are not written yet: 1." in title
    assert "No person who speaks the language" in made.labels["checked"]
    assert [epub.plain(c.children[0]) for c in made.chapters][:3] == ["Start", "Next", "Sounds to practise"]
    # A text that a person read does not hide a course that is a draft.
    info = (text / "book.yaml").read_text().replace("draft", "read").replace("name:", "readers: [Tolo], name:")
    (text / "book.yaml").write_text(info)
    assert book.make(Courses(root), None, text).state == "read"
    assert book.make(Courses(root), "qaa-from-en", text).state == "draft"


def test_a_foreign_word_stands_out_in_a_sentence(root, text, tmp_path):
    (text / "01-start.md").write_text('# A <span lang="qaa">mi</span>\n\nSay <span lang="qaa">ulu</span>, `x`.\n\n'
                                      '| A |\n| - |\n| <span lang="qaa">mi</span> |\n')
    made = book.make(Courses(root), folder=text)
    page = pages(made, tmp_path)["EPUB/c001.xhtml"]
    assert page.count('class="word"') == 1 and 'class="word">ulu</span>' in page
    assert pdf.render(made, plain=True)[0].startswith(b"%PDF")
    # Letters of another script stand out without help.
    (text / "book.yaml").write_text("{state: draft, language: en, name: moon, title: The moon, scripts: {qaa: Hans}}")
    assert 'class="word"' not in pages(book.make(Courses(root), folder=text), tmp_path)["EPUB/c001.xhtml"]


def test_a_name_needs_no_meaning(root, tmp_path):
    file = root / "languages/qaa/units/a1-u01.yaml"
    data = json.loads(file.read_text())
    data["words"].append({"id": "qaa.w.tolo", "text": "Tolo", "kind": "name", "readings": {"moon": "tolo"}})
    file.write_text(json.dumps(data))
    unit = pages(book.make(Courses(root), "qaa-from-en"), tmp_path)["EPUB/c003.xhtml"]
    assert "<td>a name</td>" in unit


def test_the_files_are_well_formed_and_name_their_languages(root, text, tmp_path):
    made = book.make(Courses(root), "qaa-from-en", text, edition="0.1.0", date="2027-01-31")
    _, cover = pdf.render(made, plain=True)
    parts = pages(made, tmp_path, cover)
    for name, x in parts.items():
        if name.endswith(("xhtml", "opf", "xml")):
            ET.fromstring(x)
    assert next(iter(parts)) == "mimetype"
    assert '<span lang="qaa" xml:lang="qaa" class="word">ulu</span> <em>now</em>' in parts["EPUB/c001.xhtml"]
    assert "2027-01-31T00:00:00Z" in parts["EPUB/package.opf"]
    assert "Edition 0.1.0, 2027-01-31" in parts["EPUB/title.xhtml"]
    with zipfile.ZipFile(tmp_path / "x.epub") as z:
        assert z.read("EPUB/cover.png").startswith(b"\x89PNG")


def test_the_tag_of_a_language_names_a_script_that_changes_the_letters():
    made = book.Book("x", "x", "en", {"zz": "Hans", "yy": "Jpan", "en": "Latn"}, {}, "draft")
    assert [made.tag(c) for c in ("zz", "yy", "en", "other")] == ["zz-Hans", "yy", "en", "other"]
    looks = [pdf.Writer(made).look(c) for c in ("zz", "yy", "en")]
    assert '"Noto Serif SC"' in looks[0] and 'region: "cn"' in looks[0]
    assert '"Noto Serif JP"' in looks[1] and 'region: "jp"' in looks[1]
    assert "region" not in looks[2]


def test_the_same_book_has_the_same_bytes(root, text, tmp_path, monkeypatch):
    monkeypatch.setattr(pdf, "render", functools.partial(pdf.render, plain=True))
    for out in ("a", "b"):
        options = ["--text", str(text), "--out", str(tmp_path / out)]
        assert main(["--root", str(root), "book", "qaa-from-en", *options]) == 0
    for name in ("moon.pdf", "moon.epub"):
        first, second = ((tmp_path / out / name).read_bytes() for out in ("a", "b"))
        assert first == second and len(first) > 1000
    assert (tmp_path / "a/moon.pdf").read_bytes().startswith(b"%PDF")


def test_a_letter_with_no_font_stops_the_book(text):
    (text / "02-next.md").write_text("# Next\n\nA letter: \U00012000.\n")
    with pytest.raises(BookError, match="moon"):
        pdf.render(book.make(Courses(text), None, text), plain=True)


@pytest.mark.parametrize("chapter, message", [
    ("No title.", "starts with a title"), ("# A\n\n<b>x</b>", "HTML in a chapter"),
    ("# A\n\n<div>x</div>", "HTML in a"), ('# A\n\n<span lang="qaa">x', "no end"),
    ("# A\n\n[x](b.md)", "full address"), ("# A\n\n![x](b.png)", "no `image`")])
def test_a_mistake_in_a_chapter_has_a_message(text, chapter, message):
    (text / "03-bad.md").write_text(chapter)
    with pytest.raises(BookError, match=message):
        book.make(Courses(text), None, text)


def test_the_licence_of_the_language_is_on_the_first_page(root):
    file = root / "languages/qaa/language.yaml"
    file.write_text(json.dumps(load(file) | {"licence": "CC-BY-SA-4.0"}))
    assert "has the licence CC-BY-SA-4.0." in book.make(Courses(root), "qaa-from-en").licence


@pytest.mark.parametrize("main,all", [("", "x: y"), ("Free.", "Free. x: y"), ("自由。", "自由。x: y")])
def test_the_two_sentences_about_the_licence_stand_well(main, all):
    course = {"name": "x", "licence": "y"}
    assert book.licence_of(course, {"licence_language": "{language}: {licence}"}, main) == all
    assert book.licence_of({"name": "x"}, {}, main) == main



@pytest.mark.parametrize("info, message", [
    ("{language: en, name: x, title: x}", "no `state`"), ("{state: draft, language: en, title: x}", "no `name`"),
    ("{state: new, language: en, name: x, title: x}", "the state is one of"),
    ("{state: read, language: en, name: x, title: x}", "`readers` has no name")])
def test_a_mistake_in_the_settings_has_a_message(text, info, message):
    (text / "book.yaml").write_text(info)
    with pytest.raises(BookError, match=message):
        book.make(Courses(text), None, text)


def test_labels_are_in_the_language_of_the_learner(root, tmp_path):
    (tmp_path / "labels.yaml").write_text('{key: Schlüssel, colon: " : "}')
    made = book.make(Courses(root), "qaa-from-en", labels=tmp_path / "labels.yaml")
    assert made.chapters[-1].children[0].children == ["Schlüssel"]
    (tmp_path / "labels.yaml").write_text("{licence: Free for all}")
    assert book.make(Courses(root), "qaa-from-en", labels=tmp_path / "labels.yaml").licence == "Free for all"
    (tmp_path / "labels.yaml").write_text("{keys: x}")
    with pytest.raises(BookError, match="keys"):
        book.make(Courses(root), "qaa-from-en", labels=tmp_path / "labels.yaml")


def test_each_unit_that_nobody_has_read_says_so(root):
    unit, line = root / "languages/qaa/units/a1-u01.yaml", "has read this unit"
    assert line in str(book.make(Courses(root), "qaa-from-en").chapters)
    texts = [root / "languages/en/texts/points.yaml", root / "languages/en/texts/topics/greet.yaml"]
    for file in (unit, *texts):
        data = json.loads(file.read_text())
        file.write_text(json.dumps({**data, "state": "read", "readers": ["Reader A 2027-02-01"]}))
    assert line not in str(book.make(Courses(root), "qaa-from-en").chapters)


def test_a_font_is_the_font_that_the_program_names(tmp_path, monkeypatch):
    monkeypatch.setattr("urllib.request.urlopen", lambda *a, **k: io.BytesIO(b"not a font"))
    with pytest.raises(BookError, match="is not the font"):
        pdf.fonts([], tmp_path)
    assert not list(tmp_path.iterdir())


def test_long_columns_share_the_width_of_the_page():
    long = "One new thing: a dialogue or a pattern"
    assert pdf.shares([["Minutes", "4"], ["What you do", long], ["Why", long]]) == ["auto", "23.5fr", "23.5fr"]
    # Wide letters can break at each place, so their column can become narrow.
    word, meaning = (float(x.removesuffix("fr")) for x in pdf.shares([["Word", "語" * 8], ["Meaning", "x y " * 22]]))
    assert word < 16 < meaning


def test_a_long_word_gets_its_place_in_a_table():
    rows = [["いらっしゃいませ"] * 2, ["いらっしゃいませ"] * 2, ["arigatō", "gozaimashitakara"], ["yes " * 12, "no"]]
    wide = [float(x.removesuffix("fr")) for x in pdf.shares(rows)]
    assert wide[2] / sum(wide) * pdf.LINE > len("gozaimashitakara")


def test_no_text_can_be_code():
    made = book.Book("x", "x", "en", {}, {}, "draft")
    assert pdf.Writer(made).one(el("p", '#read("x"); \\ "')) == '#par[#"#read(\\"x\\"); \\\\ \\"";];\n'
