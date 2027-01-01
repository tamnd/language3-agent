"""Tests of the archive of a book. They need only Python."""

import hashlib
import io
import json
import pathlib
import sys
import tarfile
import tempfile
import tomllib

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from l3audio import pack


def book(folder, name="vi-from-en-a1", tracks=("01-01", "01-02"), sound=b"sound"):
    d = pathlib.Path(folder) / name
    d.mkdir(parents=True)
    voice = dict(voice=dict(id="vi-1", name="One"), engine=dict(name="E", version="1", source="s"))
    voice |= dict(licence=dict(audio="CC-BY-SA-4.0"), credit="C")
    for t in tracks:
        cue = dict(speaker="minh", text="Chào em!", start=0.1, end=1.0)
        r = dict(seconds=30.0, sha256=dict(m4a="x"), cues=[cue], speakers=dict(minh=voice))
        for ending in ("", ".slow"):
            (d / f"{t}{ending}.m4a").write_bytes(sound + t.encode())
            (d / f"{t}{ending}.json").write_text(json.dumps(r))
    (d / "index.json").write_text("{}")
    return dict(name=name, tracks=[dict(id=t, lines=[dict(text="Chào em!")]) for t in tracks])


def test_archive():
    with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
        for folder in (a, b):
            name, _, seconds = pack.pack(book(folder), folder, folder + "/out")
            assert seconds == 60
        data = (pathlib.Path(a) / "out" / name).read_bytes()
        assert data == (pathlib.Path(b) / "out" / name).read_bytes()  # the same sound gives the same archive
        full = hashlib.sha256(data).hexdigest()
        assert name == f"vi-from-en-a1-{full[:12]}.tar.gz"
        rows = tomllib.loads((pathlib.Path(a) / "out/audio.toml").read_text())
        assert rows == {"vi-from-en-a1": dict(file=name, sha256=full)}
        with tarfile.open(fileobj=io.BytesIO(data)) as t:
            assert sorted(t.getnames()) == sorted(
                [
                    f"vi-from-en-a1/{n}{kind}.{end}"
                    for n in ("01-01", "01-02")
                    for kind in ("", ".slow")
                    for end in ("m4a", "json")
                ]
                + ["vi-from-en-a1/index.json"]
            )
            listed = json.load(t.extractfile("vi-from-en-a1/index.json"))
        line = listed["tracks"]["01-01"]["lines"][0]
        assert line["text_sha256"] == hashlib.sha256("Chào em!".encode()).hexdigest() and line["voice"] == "vi-1"


def test_two_books_and_a_new_version():
    with tempfile.TemporaryDirectory() as d:
        out = pathlib.Path(d) / "out"
        first, _, _ = pack.pack(book(d + "/1"), d + "/1", out)
        pack.pack(book(d + "/1", name="ja-from-en-a1"), d + "/1", out)
        second, _, _ = pack.pack(book(d + "/2", sound=b"new"), d + "/2", out)
        assert first != second and not (out / first).exists()
        assert sorted(tomllib.loads((out / "audio.toml").read_text())) == ["ja-from-en-a1", "vi-from-en-a1"]


def test_a_person_who_says_nothing():
    with tempfile.TemporaryDirectory() as d:
        b = book(d)
        b["tracks"][0]["lines"].insert(0, dict(text="..."))  # the pause has no sound, so the track has no cue for it
        assert pack.voiced(b["tracks"][0]) == [dict(text="Chào em!")]
        pack.pack(b, d, d + "/out")
        b["tracks"][0]["lines"].insert(0, dict(text="Vâng."))
        with pytest.raises(SystemExit):
            pack.pack(b, d, d + "/out")


def test_a_book_with_a_hole_gets_no_archive():
    with tempfile.TemporaryDirectory() as d:
        b = book(d)
        b["tracks"].append(dict(id="01-03", lines=[]))
        with pytest.raises(SystemExit):
            pack.pack(b, d, d + "/out")


def test_an_old_slow_version_gets_no_archive():
    with tempfile.TemporaryDirectory() as d:
        b = book(d)
        p = next(pathlib.Path(d).rglob("01-01.slow.json"))
        r = json.loads(p.read_text())
        r["cues"] = [dict(r["cues"][0], text="Chào chị!")]
        p.write_text(json.dumps(r))
        with pytest.raises(SystemExit):
            pack.pack(b, d, d + "/out")


def test_a_book_with_a_new_text_gets_no_archive():
    with tempfile.TemporaryDirectory() as d:
        b = book(d)
        b["tracks"][0]["lines"][0]["text"] = "Chào chị!"
        with pytest.raises(SystemExit):
            pack.pack(b, d, d + "/out")
