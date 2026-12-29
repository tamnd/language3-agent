"""The deck for Anki and the table. The language of the test does not exist, and its words have readings."""

import csv
import hashlib
import io
import json
import os
import re
import sqlite3
import subprocess
import zipfile

import pytest
from test_book import FILES
from test_pack import record, sound

from lhb import anki
from lhb.__main__ import main
from lhb.check import check
from lhb.data import Courses

PAIR = "qaa-from-en"
UNIT = "languages/qaa/units/a1-u01.yaml"
TOPIC = "languages/en/texts/topics/greet.yaml"
SENTENCE = "qaa-a1-u01-s01"


@pytest.fixture
def root(tmp_path):
    for name, data in FILES.items():
        path = tmp_path / "root" / f"{name}.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data))
    change(tmp_path / "root" / TOPIC, lambda d: d["ideas"].update(see="see"))
    return tmp_path / "root"


@pytest.fixture
def run(root, tmp_path):
    """Run the command and give the files that it wrote."""
    def run(*more, status=0, out="out", date="2027-01-31"):
        options = [*(more or ("--anki", "--csv")), "--out", str(tmp_path / out), *(["--date", date] if date else [])]
        got = main(["--root", str(root), "export", PAIR, *options])
        assert got == status, [str(p) for p in check(Courses(root)) if p.level == "error"]
        folder = tmp_path / out
        return {p.name: p.read_bytes() for p in folder.iterdir()} if folder.is_dir() else {}
    return run


@pytest.fixture
def audio(tmp_path):
    folder = tmp_path / "audio/qaa/a1-u01"
    folder.mkdir(parents=True)
    clips(folder)
    return folder


def clips(folder, **more):
    """A clip for the sentence, a clip for a word, and a clip that belongs to no item."""
    text = ""
    for name, says in ((SENTENCE, "Ulu, mi!"), ("qaa.w.ulu", "ulu"), ("qaa-a1-u01-s09", "x")):
        data = sound(len(says) / 100)
        (folder / f"{name}-s-f1.wav").write_bytes(data)
        text += record(f"{name}-s-f1", data, **{"text": json.dumps(says), "lang": "qaa", **more})
    (folder / "records.yaml").write_text(text)


def change(path, edit):
    data = json.loads(path.read_text())
    edit(data)
    path.write_text(json.dumps(data))


class Deck:
    """What a program finds in a package."""
    def __init__(self, files, tmp_path):
        with zipfile.ZipFile(io.BytesIO(files[f"{PAIR}.apkg"])) as z:
            self.files = {n: z.read(n) for n in z.namelist()}
        (tmp_path / "x.anki2").write_bytes(self.files["collection.anki2"])
        db = sqlite3.connect(tmp_path / "x.anki2")
        db.row_factory = sqlite3.Row
        assert db.execute("pragma integrity_check").fetchone()[0] == "ok"
        self.media = json.loads(self.files["media"])
        self.col = db.execute("select * from col").fetchone()
        self.rows = [dict(r) for r in db.execute("select * from notes order by rowid")]
        self.cards = [dict(r) for r in db.execute("select * from cards order by due, ord")]
        db.close()
        self.models, self.decks = json.loads(self.col["models"]), json.loads(self.col["decks"])
        self.deck = next(d for k, d in self.decks.items() if k != "1")
        self.notes = {}
        for r in self.rows:
            fields = r["flds"].split("\x1f")
            self.notes[fields[0]] = dict(zip(anki.FIELDS, fields, strict=True)) | {"note": r}


def table(files):
    return list(csv.DictReader(io.StringIO(files[f"{PAIR}.csv"].decode("utf-8-sig"), newline="")))


def test_a_note_has_the_text_the_reading_the_meaning_and_the_state(run, tmp_path):
    deck = Deck(run(), tmp_path)
    assert set(deck.notes) == {"qaa.w.ulu", "qaa.w.mi", SENTENCE}
    note = deck.notes[SENTENCE]
    assert note["Text"] == "Ulu, mi!"
    assert note["Shown"] == ('<div lang="qaa" dir="ltr" xml:lang="qaa"><span lang="qaa" xml:lang="qaa">'
                             '<ruby>U<rt>o</rt></ruby>lu, mi!</span></div>')
    assert "moon sign: " in note["Reading"] and ">olu mi<" in note["Reading"]
    assert "I see the &lt;sun&gt; &amp; #you." in note["Meaning"]
    assert "sun; day · see" in note["Gloss"]
    assert "No person who speaks the language has read this unit." in note["State"]
    assert note["Sound"] == ""
    assert note["note"]["tags"] == " a1-u01 sentence "
    assert "sun; day" in deck.notes["qaa.w.ulu"]["Meaning"]


def test_a_note_has_two_cards_that_show_all_fields(run, tmp_path):
    deck = Deck(run(), tmp_path)
    assert [(c["ord"], c["due"], c["type"], c["queue"]) for c in deck.cards] == [
        (i, n, 0, 0) for n in (1, 2, 3) for i in (0, 1)]
    assert {c["did"] for c in deck.cards} == {deck.deck["id"]} and {c["nid"] for c in deck.cards} == {
        r["id"] for r in deck.rows}
    (model,) = deck.models.values()
    for card in model["tmpls"]:
        names = set(re.findall(r"{{[#/]?(\w+)}}", card["qfmt"] + card["afmt"])) - {"FrontSide"}
        assert names == set(anki.FIELDS) - {"Id", "Text"}


def test_the_credits_are_in_the_deck_and_in_each_note(run, root, audio, tmp_path):
    def more(data):
        data["sentences"][0] |= {"source": "tatoeba:12", "licence": "CC-BY-2.0", "credit": "Tolo <b>"}
    change(root / UNIT, more)
    files = run("--anki", "--csv", "--audio", str(audio.parents[1]))
    deck = Deck(files, tmp_path)
    parts = ["The licence of the course is not chosen yet", "Tolo &lt;b&gt; · tatoeba:12 · CC-BY-2.0",
             "Sound: s-f1 · test@1 · CC-BY-4.0"]
    for text in (deck.deck["desc"], deck.notes[SENTENCE]["Credits"]):
        assert all(p in text for p in parts), text
    assert "tatoeba" not in deck.notes["qaa.w.mi"]["Credits"]
    assert "No person who speaks the language has read all units of this deck." in deck.deck["desc"]
    row = next(r for r in table(files) if r["id"] == SENTENCE)
    assert row["credits"].endswith(" | Tolo <b> · tatoeba:12 · CC-BY-2.0 | Sound: s-f1 · test@1 · CC-BY-4.0")


def test_the_licence_is_the_one_of_the_books(run, root, tmp_path):
    (root / "LICENSE").write_text("SPDX-License-Identifier: CC-BY-4.0\n")
    assert "CC-BY-4.0" in Deck(run(), tmp_path).notes["qaa.w.mi"]["Credits"]
    (tmp_path / "labels.yaml").write_text("{licence: Frei für alle, unread: Niemand}")
    note = Deck(run("--anki", "--labels", str(tmp_path / "labels.yaml")), tmp_path).notes["qaa.w.mi"]
    assert "Frei für alle" in note["Credits"] and "CC-BY-4.0" not in note["Credits"] and "Niemand" in note["State"]


def test_a_unit_that_a_person_read_has_no_note_about_its_state(run, root, tmp_path):
    for file in (UNIT, "languages/en/texts/points.yaml", TOPIC):
        change(root / file, lambda d: d.update(state="read", readers=["Reader A 2027-02-01"]))
    change(root / UNIT, lambda d: d.update(story={"title": "Ulu", "lines": [SENTENCE] * 3}))
    files = run()
    deck = Deck(files, tmp_path)
    assert {n["State"] for n in deck.notes.values()} == {""} and "No person" not in deck.deck["desc"]
    assert {(r["state"], r["note"]) for r in table(files)} == {("read", "")}


def test_the_clips_are_in_the_deck(run, audio, tmp_path, capsys):
    files = run("--anki", "--csv", "--audio", str(audio.parents[1]))
    assert "3 words and sentences, 2 clips, state draft" in capsys.readouterr().out
    deck = Deck(files, tmp_path)
    names = {"0": "qaa.w.ulu-s-f1.wav", "1": f"{SENTENCE}-s-f1.wav"}
    assert deck.media == names and set(deck.files) == {"collection.anki2", "media", "0", "1"}
    assert deck.files["1"] == (audio / names["1"]).read_bytes()
    assert deck.notes[SENTENCE]["Sound"] == f"[sound:{names['1']}]"
    assert [r["sound"] for r in table(files)] == [f"qaa/a1-u01/{names['0']}", "", f"qaa/a1-u01/{names['1']}"]


def test_a_folder_with_no_clips_of_the_unit_is_no_mistake(run, tmp_path):
    (tmp_path / "empty").mkdir()
    assert Deck(run("--anki", "--audio", str(tmp_path / "empty")), tmp_path).media == {}


@pytest.mark.parametrize("more, message", [
    ({"text": "mi"}, "says \"mi\", and the course has \"ulu\""),
    ({"sha256": "f" * 64}, "is not the file that its record describes"),
    ({"lang": "en"}, "is a clip of the language `en`")])
def test_a_wrong_clip_stops_the_command(run, audio, capsys, more, message):
    clips(audio, **more)
    assert run("--anki", "--audio", str(audio.parents[1]), status=2) == {}
    assert message in capsys.readouterr().err


def test_no_text_can_be_a_command_of_anki(run, root, tmp_path):
    change(root / TOPIC, lambda d: d["messages"].update(hello="[sound:x.wav] <img src=x> \x1f {{Text}} [latex]"))
    change(root / UNIT, lambda d: d["sentences"][0].update(text="Ulu, mi! []"))
    note = Deck(run(), tmp_path).notes[SENTENCE]
    assert "&#91;sound:x.wav&#93; &lt;img src=x&gt;   {{Text}} &#91;latex&#93;" in note["Meaning"]
    assert not any("[" in note[f] or "<img" in note[f] for f in anki.FIELDS)
    assert "&#91;&#93;" in note["Text"] and "&#91;&#93;" in note["Shown"]


@pytest.mark.parametrize("text, safe", [
    ("=1+1", "'=1+1"), ("+1", "'+1"), ("-mi", "'-mi"), ("@x", "'@x"), ("\t=1", "'\t=1"), ("\r\n=1", "'\r\n=1"),
    ("＝1", "'＝1"), ("'=1", "''=1"), ("'s", "'s"), ("a=1", "a=1"), ("", "")])
def test_a_cell_is_never_a_formula(run, root, text, safe):
    change(root / TOPIC, lambda d: d["messages"].update(hello=text or "x"))
    row = next(r for r in table(run("--csv")) if r["id"] == SENTENCE)
    assert row["meaning"] == (safe or "x")


def test_the_table_has_all_items(run, root):
    def more(data):
        data["words"].append({"id": "qaa.w.tolo", "text": "Tolo, \"T\"", "kind": "name", "readings": {"moon": "tolo"}})
    change(root / UNIT, more)
    files = run()
    data, rows = files[f"{PAIR}.csv"], table(files)
    assert data.startswith(b"\xef\xbb\xbf\"id\",\"unit\",\"kind\",\"text\",\"moon\",\"meaning\"")
    assert [(r["id"], r["kind"], r["moon"], r["meaning"]) for r in rows][:3] == [
        ("qaa.w.ulu", "word", "olu", "sun; day"), ("qaa.w.mi", "word", "mi", "see"), ("qaa.w.tolo", "word", "tolo", "")]
    assert rows[2]["text"] == 'Tolo, "T"'
    assert rows[3]["note"] == "No person who speaks the language has read this unit."


def test_an_item_with_no_meaning_is_not_in_the_deck(run, root, tmp_path, capsys):
    change(root / TOPIC, lambda d: d["ideas"].pop("see"))
    assert set(Deck(run(), tmp_path).notes) == {"qaa.w.ulu", SENTENCE}
    assert "3 words and sentences, 1 with no meaning are not in the deck" in capsys.readouterr().out


def test_the_same_input_gives_the_same_files(run, audio):
    options = ["--anki", "--csv", "--audio", str(audio.parents[1])]
    first = run(*options)
    for path in audio.iterdir():
        path.touch()
    assert run(*options, out="again") == first
    # No version of SQLite and no time of the computer is in the file.
    with zipfile.ZipFile(io.BytesIO(first[f"{PAIR}.apkg"])) as z:
        assert z.read("collection.anki2")[96:100] == bytes(4)
        assert {(i.date_time, i.compress_type) for i in z.infolist()} == {((1980, 1, 1, 0, 0, 0), 0)}


def test_a_new_text_changes_the_note_and_keeps_its_ids(run, root, tmp_path):
    def more(data):
        data["words"].insert(0, {"id": "qaa.w.a", "text": "a", "kind": "noun", "means": ["sun"],
                                 "readings": {"moon": "a"}})
    first = Deck(run(), tmp_path)
    change(root / TOPIC, lambda d: d["messages"].update(hello="Hello."))
    change(root / UNIT, more)
    second = Deck(run(date="2027-02-01"), tmp_path)
    assert second.models == first.models and second.deck["id"] == first.deck["id"]
    assert second.deck["name"] == first.deck["name"] == f"Language 3.0: {PAIR}"
    cards = {c["id"]: c["nid"] for c in second.cards}
    assert all(cards[c["id"]] == c["nid"] for c in first.cards)
    assert "Hello." in second.notes[SENTENCE]["Meaning"]
    for name, old in first.notes.items():
        new = second.notes[name]["note"]
        assert (new["id"], new["guid"]) == (old["note"]["id"], old["note"]["guid"])
        assert new["mod"] == old["note"]["mod"] + 86400


def test_two_names_never_get_one_number(monkeypatch):
    monkeypatch.setattr(anki, "digest", lambda name: "0")
    used = set()
    assert [anki.number(x, used) for x in "abc"] == [10 ** 12, 10 ** 12 + 1, 10 ** 12 + 2]


def test_a_new_look_needs_a_later_time():
    """Anki takes new cards only when `LOOK` is later. Change the two values here together with the cards."""
    look = hashlib.sha256(repr((anki.FIELDS, anki.CARDS, anki.CSS)).encode()).hexdigest()[:12]
    assert (anki.LOOK, look) == (1798502400, "76c964da284e")


def test_the_date_of_the_deck_is_the_last_commit(run, root, tmp_path, capsys):
    assert run("--anki", date=None, status=2) == {}
    assert "write --date" in capsys.readouterr().err
    assert set(run("--csv", date=None)) == {f"{PAIR}.csv"}
    env = {**os.environ, "GIT_AUTHOR_DATE": "1800000000 +0000", "GIT_COMMITTER_DATE": "1800000000 +0000"}
    who = ["-c", "user.name=Tester", "-c", "user.email=tester@example.org", "-c", "commit.gpgsign=false"]
    for command in (["init", "-q"], ["add", "."], [*who, "commit", "-q", "-m", "Test"]):
        subprocess.run(["git", "-C", str(root), *command], check=True, env=env)
    assert {r["mod"] for r in Deck(run("--anki", date=None), tmp_path).rows} == {1800000000}


@pytest.mark.parametrize("options, message", [
    (["--date", "2027-01-31"], "write --anki, --csv or both"),
    (["--csv", "--audio", "nowhere"], "the folder nowhere does not exist")])
def test_a_wrong_command_has_a_message(run, capsys, options, message):
    assert run(*options, status=2) == {}
    assert message in capsys.readouterr().err


def test_a_pair_that_does_not_exist_has_a_message(root, tmp_path, capsys):
    assert main(["--root", str(root), "export", "qaa-from-xx", "--csv", "--out", str(tmp_path / "out")]) == 2
    assert "languages/xx does not exist" in capsys.readouterr().err
