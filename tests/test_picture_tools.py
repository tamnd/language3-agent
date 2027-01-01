"""The tools of tools/pictures: the people, the icons and the records. No test needs Node or a network."""

import hashlib
import pathlib
import re
import sys
import xml.etree.ElementTree as ET

import pytest
import yaml

ROOT = pathlib.Path(__file__).parents[1] / "tools/pictures"
sys.path.insert(0, str(ROOT))

import records as r  # noqa: E402

PEOPLE, ICONS = r.data("people.json"), r.data("icons.json")
PARTS = {"hair", "body", "nose", "brows", "eyes", "lips", "beard", "glasses", "gesture"}
ANIMALS = sorted((ROOT / "animals").glob("*/*.svg"))


@pytest.fixture(autouse=True)
def no_renderer(monkeypatch):
    monkeypatch.setattr(r, "crop", lambda svg: svg)


def three(texts):
    assert list(texts) == ["en", "vi", "zh"] and all(texts.values())
    assert re.search("[\u4e00-\u9fff]", texts["zh"]) or texts["zh"] == texts["en"]


@pytest.mark.parametrize("key", PEOPLE)
def test_a_person_is_complete(key):
    person = PEOPLE[key]
    assert re.fullmatch(r"[a-z]+/[a-z]+[0-9]?", key)
    three(person["name"])
    three(person["look"])
    if "parts" not in person:
        return
    assert PARTS - {"beard", "glasses", "gesture"} <= set(person["parts"]) <= PARTS
    assert set(person.get("own", [])) <= set(r.OWN_PARTS) <= set(r.data("own.json"))
    assert set(person.get("moods", {})) <= {"happy", "surprised"}
    for changed in person.get("moods", {}).values():
        assert set(changed) <= PARTS


def test_two_people_in_one_book_are_different():
    """People with the same hair have other clothes, and also another hat, beard or pair of glasses."""
    seen = {}
    for key, person in PEOPLE.items():
        if "parts" not in person:
            continue
        if "same" in person:    # one person with two names in the book
            assert person["parts"] == PEOPLE[person["same"]]["parts"], key
            continue
        parts = person["parts"]
        head = (parts.get("beard"), parts.get("glasses"), tuple(person.get("own", [])), person.get("child"))
        same = seen.setdefault((key.split("/")[0], parts["hair"], person.get("light")), [])
        for other, body, other_head in same:
            assert parts["body"] != body and head != other_head, f"{key} looks like {other}"
        same.append((key, parts["body"], head))


def test_each_animal_has_a_text_and_is_a_drawing_of_its_own():
    assert {f"{p.parent.name}/{r.split(p.stem)[1]}" for p in ANIMALS} == {k for k in PEOPLE if "parts" not in PEOPLE[k]}
    for path in ANIMALS:
        root = ET.fromstring(path.read_text(encoding="utf-8"))
        assert root.tag.endswith("svg")
        assert not [e for e in root.iter() if e.tag.endswith(("image", "script", "text"))]


def test_own_parts_are_drawings():
    for drawing in r.data("own.json").values():
        ET.fromstring(f"<g>{drawing}</g>")


def test_each_word_has_a_known_icon():
    for icon in ICONS["icons"].values():
        three(icon)
    for names in ICONS["asked"].values():
        for icon in names.values():
            assert icon in ICONS["icons"] or (ROOT / "animals" / f"{icon}.svg").exists()
    assert not [i for i in ICONS["icons"] if i.endswith("-logo")]


def test_each_icon_that_phosphor_does_not_have_has_a_drawing():
    files = {f"{p.parent.name}/{p.stem}" for p in ROOT.glob("icons/*/*.svg")}
    assert files == {i for i in ICONS["icons"] if "/" in i}
    assert {i.split("/")[0] for i in files} == set(r.SETS)
    assert all((ROOT / "icons" / name / "LICENSE").exists() for name in r.SETS if name != "own")
    for icon in files:
        svg = (ROOT / "icons" / f"{icon}.svg").read_text(encoding="utf-8")
        svg = svg if icon.startswith("own/") else r.fit(svg)
        root = ET.fromstring(svg)
        assert root.get("viewBox") == "0 0 256 256" and root.get("stroke") == "currentColor"
        assert "class" not in svg and "M0 0h24" not in svg
        assert not [e for e in root.iter() if e.tag.endswith(("image", "script", "text"))]


def test_the_parts_of_a_mood():
    person = {"parts": {"hair": "1", "lips": "2", "eyes": "3", "gesture": "wave"}, "moods": {"happy": {"eyes": "9"}}}
    assert r.chosen(person, "body", "normal") == person["parts"]
    assert r.chosen(person, "face", "happy") == {"hair": "1", "lips": "25", "eyes": "9", "brows": "12"}


def test_the_record_says_what_is_changed():
    person = {"parts": {"hair": "bald", "body": "01", "glasses": "02"}, "own": ["lines"]}
    text = r.changes(person)
    assert "own drawing of the head" in text and "lines of age" in text and "brows moved up" in text
    assert "clothes" not in text


def check(folder):
    count = 0
    for path in folder.glob("*/*.svg"):
        record = yaml.safe_load(path.with_suffix(".yaml").read_text(encoding="utf-8"))
        assert record["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
        assert record["file"] == path.name and record["id"] == f"{path.parent.name}/{path.stem}"
        assert record["licence"] in ("CC0 1.0", "MIT", "ISC") and record["source"] and record["author"]
        assert record["width"] > 0 and record["retrieved"] == "2026-01-02"
        three(record["alt"])
        count += 1
    return count


def test_people_get_records(tmp_path):
    drawn = tmp_path / "drawn/vi"
    drawn.mkdir(parents=True)
    for name in ("face-lan", "face-lan-happy", "body-lan"):
        (drawn / f"{name}.svg").write_text('<svg viewBox="0 0 990 990"><g/></svg>\n', encoding="utf-8")
    out = tmp_path / "out"
    r.main(["--date", "2026-01-02", "people", str(drawn.parent), str(out)])
    assert check(out) == 3 + len(ANIMALS)
    record = yaml.safe_load((out / "vi/face-lan-happy.yaml").read_text(encoding="utf-8"))
    assert record["mood"] == "happy" and record["options"]["lips"] == "25" and "gesture" not in record["options"]
    assert record["alt"]["en"].endswith("The face is happy.")
    raven = yaml.safe_load((out / "la/face-albus.yaml").read_text(encoding="utf-8"))
    assert "options" not in raven and raven["author"] != record["author"]


def test_icons_get_records(tmp_path):
    folder = tmp_path / "set"
    folder.mkdir()
    for icon in (i for i in ICONS["icons"] if "/" not in i):
        (folder / f"{icon}.svg").write_text('<svg viewBox="0 0 256 256"></svg>', encoding="utf-8")
    out = tmp_path / "out"
    r.main(["--date", "2026-01-02", "icons", str(out), "--set", str(folder)])
    assert check(out) == len(ICONS["icons"]) + sum(map(len, ICONS["asked"].values()))
    apple = yaml.safe_load((out / "la/word-malum.yaml").read_text(encoding="utf-8"))
    assert apple["title"] == "Lucide: apple" and apple["licence"] == "ISC" and (out / "all/icon-apple.svg").exists()
    assert yaml.safe_load((out / "la/word-oliva.yaml").read_text(encoding="utf-8"))["author"] == r.OWN["author"]
    assert (out / "la/word-corvus.svg").read_text(encoding="utf-8").count("<path") > 3
