"""A pack is the same for the same data, has one licence, and has no text that no person has read."""

import hashlib
import io
import json
import re
import shutil
import wave
import zipfile

import pytest
from test_check import COURSES, LANGUAGE, TEXTS, UNIT
from test_new import edit

from lhb.__main__ import main

PAIR = "vi-from-en"


@pytest.fixture
def root(tmp_path):
    return shutil.copytree(COURSES, tmp_path / "courses")


@pytest.fixture
def made(tmp_path, root):
    """Run the command and give the files that it wrote."""
    def run(*more, status=0, out="out"):
        assert main(["--root", str(root), "pack", *more, "--out", str(tmp_path / out)]) == status
        folder = tmp_path / out
        return {p.name: p.read_bytes() for p in folder.iterdir()} if folder.is_dir() else {}
    return run


def index(files):
    return json.loads(files[f"{PAIR}.index.json"])


def course(files):
    return json.loads(next(v for k, v in files.items() if re.fullmatch(rf"{PAIR}\.[0-9a-f]{{16}}\.json", k)))


def sound(seconds):
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setparams((1, 2, 8000, 0, "NONE", ""))
        w.writeframes(bytes(int(16000 * seconds)))
    return out.getvalue()


def record(name, data, **more):
    values = {"id": name, "text": "Cho em trà đá.", "lang": "vi", "voice": "s-f1", "kind": "synthetic",
              "engine": "test@1", "licence": "CC-BY-4.0", "made": "2026-12-29",
              "sha256": hashlib.sha256(data).hexdigest(), **more}
    return "- " + "\n  ".join(f"{k}: {v}" for k, v in values.items()) + "\n"


@pytest.fixture
def audio(tmp_path):
    folder = tmp_path / "audio/vi/a1-u03"
    folder.mkdir(parents=True)
    text = ""
    for name, seconds in (("vi-a1-u03-s02-s-f1", 0.2), ("vi-a1-u03-s01-s-f1", 0.1)):
        (folder / f"{name}.wav").write_bytes(sound(seconds))
        text += record(name, sound(seconds))
    (folder / "records.yaml").write_text(text, encoding="utf-8")
    return folder


def all_read(root):
    """A person has read each file of the small course."""
    for path in root.rglob("*.yaml"):
        text = path.read_text(encoding="utf-8")
        path.write_text(re.sub(r"^state: \w+", 'state: read\nreaders: ["Tester 2026-12-29"]', text, flags=re.M),
                        encoding="utf-8")


def test_the_index_describes_each_file(made, audio):
    files = made(PAIR, "--preview", "--audio", str(audio.parents[1]))
    found = index(files)
    assert (found["schema"], found["pair"], found["preview"]) == (1, PAIR, True)
    assert [(x["kind"], x.get("unit"), x["licence"]) for x in found["files"]] == [
        ("course", None, None), ("audio", "a1-u03", "CC-BY-4.0")]
    assert {x["name"] for x in found["files"]} | {f"{PAIR}.index.json"} == set(files)
    for x in found["files"]:
        assert len(files[x["name"]]) == x["size"]
        assert hashlib.sha256(files[x["name"]]).hexdigest() == x["sha256"]
        assert x["sha256"][:16] in x["name"]


def test_the_same_data_gives_the_same_bytes(made, audio):
    first = made(PAIR, "--preview", "--audio", str(audio.parents[1]))
    for path in audio.iterdir():
        path.touch()
    assert made("--preview", "--audio", str(audio.parents[1]), out="again") == first


def test_the_audio_pack_has_the_clips_in_order(made, audio):
    files = made(PAIR, "--preview", "--audio", str(audio.parents[1]))
    with zipfile.ZipFile(io.BytesIO(next(v for k, v in files.items() if k.endswith(".zip")))) as z:
        clips = json.loads(z.read("clips.json"))
        assert [c["id"] for c in clips["clips"]] == ["vi-a1-u03-s01-s-f1", "vi-a1-u03-s02-s-f1"]
        assert z.namelist() == ["clips.json", *(c["file"] for c in clips["clips"])]
        assert z.read(clips["clips"][1]["file"]) == sound(0.2)
        assert {i.compress_type for i in z.infolist()} == {zipfile.ZIP_STORED}
    assert (clips["language"], clips["unit"], clips["licence"]) == ("vi", "a1-u03", "CC-BY-4.0")


def test_a_licence_that_nobody_chose_is_not_named(made, root):
    (root / "LICENSE").write_text("The licence is not chosen yet. The plan is CC BY 4.0.\n", encoding="utf-8")
    files = made(PAIR, "--preview")
    assert index(files)["files"][0]["licence"] is None
    assert course(files)["licence"] is None
    assert course(files)["notice"] == "The licence is not chosen yet. The plan is CC BY 4.0.\n"


def test_the_licence_comes_from_the_file(made, root):
    (root / "LICENSE").write_text("Our text.\n\nSPDX-License-Identifier: CC-BY-4.0\n", encoding="utf-8")
    assert index(made(PAIR, "--preview"))["files"][0]["licence"] == "CC-BY-4.0"


def test_the_licence_of_the_language_is_in_the_course_and_in_the_notice(made, root):
    (root / "LICENSE").write_text("Nobody has chosen a licence.\n", encoding="utf-8")
    (root / "languages/vi/LICENSE").write_text("Own text: CC BY-SA 4.0.\n", encoding="utf-8")
    edit(root / LANGUAGE, ("fold: NFC", "fold: NFC\nlicence: CC-BY-SA-4.0"))
    files = made(PAIR, "--preview")
    # Only the text in this language has the licence, so the pack itself still has none.
    assert index(files)["files"][0]["licence"] is None
    assert course(files)["course"]["licence"] == "CC-BY-SA-4.0"
    assert course(files)["notice"] == "Nobody has chosen a licence.\n\nOwn text: CC BY-SA 4.0.\n"


def test_a_language_with_the_licence_of_all_courses_keeps_its_own_text(made, root):
    (root / "LICENSE").write_text("Our text.\n\nSPDX-License-Identifier: CC-BY-SA-4.0\n", encoding="utf-8")
    (root / "languages/vi/LICENSE").write_text("Own text only, and not the names from old books.\n", encoding="utf-8")
    edit(root / LANGUAGE, ("fold: NFC", "fold: NFC\nlicence: CC-BY-SA-4.0"))
    files = made(PAIR, "--preview")
    assert index(files)["files"][0]["licence"] == course(files)["licence"] == "CC-BY-SA-4.0"
    assert course(files)["notice"] == ("Our text.\n\nSPDX-License-Identifier: CC-BY-SA-4.0\n\n"
                                       "Own text only, and not the names from old books.\n")


def test_a_text_with_another_licence_stops_the_pack(made, root, capsys):
    more = "source: 'tatoeba:1', licence: CC-BY-2.0, credit: A person"
    edit(root / UNIT, ("{id: vi-a1-u03-s01, ", f"{{id: vi-a1-u03-s01, {more}, "))
    assert made(PAIR, "--preview", status=2) == {}
    assert "`vi-a1-u03-s01` has the licence CC-BY-2.0" in capsys.readouterr().err
    (root / "LICENSE").write_text("SPDX-License-Identifier: CC-BY-2.0\n", encoding="utf-8")
    assert made(PAIR, "--preview")


def test_a_public_pack_needs_a_reader(made, root, capsys):
    assert made(PAIR, status=2) == {}
    assert "language.yaml: the state is `draft`, and a pack needs `read`" in capsys.readouterr().err
    all_read(root)
    files = made(PAIR)
    assert index(files)["preview"] is False and course(files)["preview"] is False
    assert [u["unit"] for u in course(files)["course"]["units"]] == ["a1-u03"]


def test_a_unit_that_nobody_read_stays_out(made, root, capsys):
    all_read(root)
    edit(root / UNIT, ("state: read", "state: checked"))
    assert made(PAIR, status=2) == {}
    assert "no unit has the state `read` yet" in capsys.readouterr().err


def test_a_missing_text_stops_a_public_pack(made, root, capsys):
    all_read(root)
    edit(root / TEXTS, (", thank-you: thank you", ""))
    made(PAIR, status=2)
    assert "1 texts are missing: ideas: thank-you" in capsys.readouterr().err


@pytest.mark.parametrize(("change", "message"), [
    (lambda f: (f / "vi-a1-u03-s01-s-f1.wav").write_bytes(b"x"), "is not the file that its record describes"),
    (lambda f: (f / "vi-a1-u03-s01-s-f1.wav").unlink(), "has a record and no clip"),
    (lambda f: (f / "other.wav").write_bytes(b"x"), "`other` has a clip and no record"),
    (lambda f: (f / "vi-a1-u03-s01-s-f1.mp3").write_bytes(b"x"), "has more than one clip"),
    (lambda f: (f / "records.yaml").unlink(), "records.yaml does not exist"),
    (lambda f: edit(f / "records.yaml", ("CC-BY-4.0", "CC0-1.0")), "different licences (CC-BY-4.0, CC0-1.0)"),
    (lambda f: edit(f / "records.yaml", ("  licence: CC-BY-4.0\n", "")), "'licence' is a required property"),
    (lambda f: edit(f / "records.yaml", ("kind: synthetic", "kind: person")), "'release' is a required property"),
    (lambda f: edit(f / "records.yaml", ("lang: vi", "lang: en")), "is a clip of the language `en`"),
    (lambda f: edit(f / "records.yaml", ("id: vi-", "id: ../vi-")), "does not match"),
])
def test_bad_audio_stops_the_pack(made, audio, capsys, change, message):
    change(audio)
    assert made(PAIR, "--preview", "--audio", str(audio.parents[1]), status=2) == {}
    assert message in capsys.readouterr().err


def test_an_error_in_the_data_stops_the_pack(made, root, capsys):
    edit(root / LANGUAGE, ("fold: NFC", "fold: XYZ"))
    assert made(PAIR, "--preview", status=2) == {}
    assert "run `lhb check` first" in capsys.readouterr().err


def test_a_pair_that_does_not_exist(made, capsys):
    assert made("vi-from-xx", "--preview", status=2) == {}
    assert "lhb: languages/xx does not exist" in capsys.readouterr().err


@pytest.fixture
def strokes(tmp_path):
    """A small folder `strokes` as in language3-data, for one language."""
    def source(name, *languages, licence="CC-BY-SA-3.0"):
        folder = tmp_path / "strokes" / name
        folder.mkdir(parents=True)
        rows = [{"credit": "By a person", "licence": licence, "box": [0, 0, 9, 9]},
                {"char": "水", "strokes": [{"d": "M1,1L2,2", "line": [[1, 1], [2, 2]]}]}]
        texts = {"COPYING": "The whole licence.\n",
                 "strokes.jsonl": "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)}
        for file, text in texts.items():
            (folder / file).write_text(text, encoding="utf-8")
        record = {"languages": languages, "licence_file": "COPYING",
                  "files": {k: hashlib.sha256(v.encode()).hexdigest() for k, v in texts.items()}}
        (folder / "source.json").write_text(json.dumps(record), encoding="utf-8")
        return folder.parent
    return source


def test_a_language_with_strokes_gets_them(made, strokes):
    files = made(PAIR, "--preview", "--strokes", str(strokes("one", "ja", "vi")))
    entry = index(files)["files"][-1]
    assert (entry["kind"], entry["licence"]) == ("strokes", "CC-BY-SA-3.0")
    assert re.fullmatch(r"vi-strokes\.[0-9a-f]{16}\.json", entry["name"])
    found = json.loads(files[entry["name"]])
    assert list(found) == ["schema", "language", "licence", "notice", "about", "characters"]
    assert (found["language"], found["notice"]) == ("vi", "The whole licence.\n")
    assert (found["about"]["credit"], found["characters"][0]["char"]) == ("By a person", "水")


def test_a_language_with_no_strokes_gets_no_file(made, strokes):
    folder = strokes("one", "ja")
    assert made(PAIR, "--preview", "--strokes", str(folder), out="with") == made(PAIR, "--preview", out="without")


def test_two_sources_for_one_language_stop_the_pack(made, strokes, capsys):
    strokes("one", "vi")
    assert made(PAIR, "--preview", "--strokes", str(strokes("two", "vi")), status=2) == {}
    assert "one and two both have strokes for `vi`" in capsys.readouterr().err


def test_changed_strokes_stop_the_pack(made, strokes, capsys):
    folder = strokes("one", "vi")
    (folder / "one/COPYING").write_text("Another licence.\n", encoding="utf-8")
    assert made(PAIR, "--preview", "--strokes", str(folder), status=2) == {}
    assert "this is not the file that source.json describes" in capsys.readouterr().err


def test_a_folder_with_no_strokes_stops_the_pack(made, tmp_path, capsys):
    assert made(PAIR, "--preview", "--strokes", str(tmp_path), status=2) == {}
    assert "has no strokes" in capsys.readouterr().err
