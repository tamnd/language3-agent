"""The page for a reader, and the answers that come back. These come from outside, so the tests also try bad files."""

import base64
import hashlib
import html.parser
import json
import re
import shutil

import pytest
from test_check import COURSES, UNIT
from test_new import edit

from lhb.__main__ import main
from lhb.check import check
from lhb.data import Courses
from lhb.reader import LIMIT, PAGE, Sheet, line_of, plain

UI = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (PAGE / "ui").glob("*.json")}
SCRIPT = (PAGE / "reader.js").read_text(encoding="utf-8")


class Parts(html.parser.HTMLParser):
    """The elements of the page as a browser sees them."""

    def __init__(self, text):
        super().__init__()
        self.tags, self.inside = [], []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    def handle_data(self, data):
        if self.tags and self.tags[-1][0] in ("script", "style") and data.strip():
            self.inside.append(data)


@pytest.fixture
def course(tmp_path):
    return shutil.copytree(COURSES, tmp_path / "courses")


@pytest.fixture
def run(course, capsys):
    def call(*args):
        code = main(["--root", str(course), "reader", *map(str, args)])
        out = capsys.readouterr()
        return code, out.out + out.err
    return call


@pytest.fixture
def page(course, run, tmp_path):
    def make(*args):
        out = tmp_path / "page.html"
        code, text = run("vi", "a1-u03", *args, "--out", out)
        assert code == 0, text
        parts = Parts(out.read_text(encoding="utf-8"))
        return parts, json.loads(parts.inside[1])
    return make


@pytest.fixture
def answers(course, tmp_path):
    """A file as the page saves it. The reader agrees with all lines, and `change` can edit the file."""
    def make(change=lambda d: None, source=None):
        items = Sheet(Courses(course), "vi", "a1-u03", source).items
        data = {"format": "language3-reader-1", "language": "vi", "unit": "a1-u03", "from": source,
                "reader": "Test Name", "date": "2026-12-29", "remark": "", "answers": [
                    {"key": x["key"], "texts": x["texts"],
                     "verdict": "wrong" if x["kind"] == "answers-mistake" else "natural"} for x in items]}
        change(data)
        file = tmp_path / "answers.json"
        file.write_text(json.dumps(data), encoding="utf-8")
        return file
    return make


def files(root):
    return {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}


def test_the_page_has_each_line_of_the_unit(course, page):
    unit = Courses(course).languages["vi"]["units"]["a1-u03"].data
    texts = {t for x in page()[1]["items"] for t in x["texts"]}
    assert {s["text"] for s in unit["sentences"]} | {w["text"] for w in unit["words"]} <= texts
    kinds = {x["kind"] for x in page()[1]["items"]}
    assert {"scene", "word", "answers-right", "answers-mistake"} <= kinds


def test_the_page_for_the_texts_for_learners(page):
    data = page("--from", "en")[1]
    assert data["ui_lang"] == "en"
    assert {"meaning", "word-meaning", "situation"} <= {x["kind"] for x in data["items"]}


@pytest.mark.parametrize("args", [(), ("--from", "en")])
def test_the_page_can_load_nothing(page, args):
    parts, _ = page(*args)
    names = [t for t, _ in parts.tags]
    assert names == ["html", "head", "meta", "meta", "meta", "meta", "meta", "title", "style", "body", "main", "script",
                     "script"]
    assert not [a for _, attrs in parts.tags for a in attrs if a in ("src", "href") or a.startswith("on")]
    policy = next(a["content"] for _, a in parts.tags if a.get("http-equiv") == "Content-Security-Policy")
    rules = dict(r.strip().split(" ", 1) for r in policy.split(";"))
    style, _, script = parts.inside
    for rule, text in (("style-src", style), ("script-src", script)):
        assert rules[rule] == f"'sha256-{base64.b64encode(hashlib.sha256(text.encode()).digest()).decode()}'"
    assert rules["default-src"] == "'none'"
    assert "http" not in style + script
    assert "innerHTML" not in script


def test_a_text_cannot_leave_the_data(course, page):
    bad = "</script><script>alert(1)</script><!-- @JS@ &amp; \u2028"
    before = Courses(course).languages["vi"]["units"]["a1-u03"].data["scene"]["place"]
    edit(course / UNIT, (before, "PLACE"))
    text = (course / UNIT).read_text(encoding="utf-8")
    line = next(x for x in text.splitlines() if "PLACE" in x)
    (course / UNIT).write_text(
        text.replace(line, line.split("place:")[0] + "place: " + json.dumps(bad)), encoding="utf-8")
    parts, data = page()
    assert data["items"][0]["place"]["text"] == bad
    assert [t for t, _ in parts.tags].count("script") == 2


def test_each_language_of_the_page_has_all_words():
    """A new language of the page is one new file. The page asks only for words that each file has."""
    kinds = set(re.findall(r'"((?:answers|word|can)-\w+|scene|sentence|story|variety|title|word|meaning|rule|situation|'
                           r'note|task|goal|culture)"', (PAGE.parent / "reader.py").read_text(encoding="utf-8")))
    kinds |= {f"answers-{k}" for k in ("right", "noted", "mistake")}
    needed = {f"kind_{k}" for k in kinds} | {"fact_forms", "fact_classifier"}
    needed |= set(re.findall(r'"((?:ask|help)_\w+)"', SCRIPT))
    needed |= {k for call in re.findall(r"say\(([^`]*?)[,)]", SCRIPT) for k in re.findall(r'"(\w+)"', call)}
    for name, words in UI.items():
        assert needed <= set(words), name
        assert set(words) == set(UI["en"]), name
        for key, text in words.items():
            assert text.strip(), f"{name}: {key}"
            assert set(re.findall(r"\{\w+\}", text)) == set(re.findall(r"\{\w+\}", UI["en"][key])), f"{name}: {key}"


def test_the_script_has_no_rule_for_one_language():
    codes = {"vi", "en", "zh", "ja", "ko", "eo", "la", "sjn"}
    assert not codes & set(re.findall(r"""["'`](\w+)["'`]""", SCRIPT))
    assert not re.search(r"\b(Vietnamese|English|Chinese|Japanese|pinyin|kana)\b", SCRIPT, re.I)


def test_a_reader_who_agrees_changes_nothing_without_the_flag(course, run, answers):
    before = files(course)
    code, out = run("--take", answers())
    assert code == 0
    assert "read by Test Name on 2026-12-29" in out
    assert "open points: 0" in out
    assert files(course) == before


def test_the_report_has_the_file_and_the_line(course, run, answers):
    def change(data):
        data["answers"][0].update(verdict="wrong", correction="Better.\n\u001b[31m", remark="A remark")
    code, out = run("--take", answers(change))
    text = Courses(course).languages["vi"]["units"]["a1-u03"]
    first = Sheet(Courses(course), "vi", "a1-u03").items[0]
    number = int(re.search(re.escape(UNIT) + r":(\d+): ", out)[1])
    assert first["key"] in text.text.splitlines()[number - 1]
    assert "  correction: Better. [31m\n  remark: A remark" in out
    assert (code, "\u001b" in out) == (0, False)


def test_the_flag_signs_a_checked_unit(course, run, answers):
    text = (course / UNIT).read_text(encoding="utf-8")
    if "state: checked" not in text:
        (course / UNIT).write_text(re.sub(r"(?m)^state: \w+", "state: checked", text), encoding="utf-8")
    old = Courses(course).languages["vi"]["units"]["a1-u03"].data
    code, out = run("--take", answers(lambda d: d.update(reader='A "B" # c: d')), "--sign")
    assert code == 0, out
    new = Courses(course).languages["vi"]["units"]["a1-u03"].data
    assert new["state"] == "read"
    assert new["readers"][-1] == 'A "B" # c: d 2026-12-29'
    assert {**new, "state": 0, "readers": 0} == {**old, "state": 0, "readers": 0}
    assert [str(p) for p in check(Courses(course)) if p.level == "error"] == []
    code, out = run("--take", answers(), "--sign")
    assert (code, "can only sign a `checked` unit" in out) == (2, True)


@pytest.mark.parametrize(("change", "message"), [
    (lambda d: d.update(reader=" "), "the file has no name"),
    (lambda d: d["answers"].pop(), "1 lines have no answer"),
    (lambda d: d["answers"][0].update(texts=["Old text"]), "1 lines have changed"),
    (lambda d: d["answers"][0].update(verdict="understandable"), "does not agree"),
    (lambda d: d.update(remark="The scene is odd."), "does not agree"),
])
def test_the_flag_does_not_sign(course, run, answers, change, message):
    before = files(course)
    code, out = run("--take", answers(change), "--sign")
    assert (code, message in out) == (2, True), out
    assert files(course) == before


def test_the_flag_does_not_sign_the_texts_for_learners(course, run, answers):
    before = files(course)
    assert run("--take", answers(source="en"))[0] == 0
    assert run("--take", answers(source="en"), "--sign")[0] == 2
    assert files(course) == before


@pytest.mark.parametrize("change", [
    lambda d: d.update(format="other"),
    lambda d: d.update(language="../../x"),
    lambda d: d.update(unit="../a1-u03"),
    lambda d: d.update(date="2026-13-40"),
    lambda d: d.update(more=1),
    lambda d: d["answers"][0].update(verdict="fine"),
    lambda d: d["answers"][0].update(correction="x" * 5001),
])
def test_a_file_with_another_form(run, answers, change):
    code, out = run("--take", answers(change))
    assert (code, "is not a file with the answers of a reader" in out) == (2, True), out


@pytest.mark.parametrize("content", [b"", b"no json", b"\xff\xfe\x00", b"[" * 200_000, b"[]", b" " * (LIMIT + 1)])
def test_a_file_that_is_no_file_of_ours(run, tmp_path, content):
    file = tmp_path / "x.json"
    file.write_bytes(content)
    code, out = run("--take", file)
    assert (code, out.count("\n"), out.startswith("lhb: x.json ")) == (2, 1, True), out


@pytest.mark.parametrize(("args", "message"), [
    ((), "write `lhb reader"), (("vi", "a1-u03"), "write `lhb reader"),
    (("xx", "a1-u03", "--out", "x"), "languages/xx does not exist"),
    (("vi", "a1-u77", "--out", "x"), "a1-u77.yaml does not exist"),
    (("vi", "a1-u03", "--from", "vi", "--out", "x"), "no texts for learners"),
    (("--take", "nothing.json"), "nothing.json"),
])
def test_messages(run, args, message):
    code, out = run(*args)
    assert (code, message in out) == (2, True), out


def test_plain_keeps_the_joiners_of_a_script():
    assert plain("a\u200cb\u202ec\ud800d\n e") == "a\u200cb c d e"


def test_the_line_of_a_value():
    assert line_of("a: 1\nb:\n  - x\n  - {c: 2,\n     d: 3}\n", ("b", 1, "d")) == 5
