"""Tests of the tracks of a book, with a false voice made of tones. It needs ffmpeg, but no engine and no model."""

import hashlib
import json
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import numpy as np
from l3audio import make, sound, tracks


class FalseMaker:
    def __init__(self, out, voices=None, takes=4):
        self.out, self.reg, self.made = pathlib.Path(out), make.registry(voices), 0

    def make(self, line):
        folder = self.out / line["language"]
        folder.mkdir(parents=True, exist_ok=True)
        record = folder / f"{line['id']}.json"
        if record.exists():
            return json.loads(record.read_text()), False
        t = np.arange(sound.RATE) / sound.RATE
        x = np.concatenate([np.zeros(4800), 0.1 * np.sin(2 * np.pi * (200 + len(line["text"])) * t), np.zeros(9600)])
        clips = {}
        for kind in ("natural", "slow"):
            wav = folder / f"{line['id']}.{kind}.wav"
            sound.write_wav(wav, x)
            digest = dict(wav=hashlib.sha256(wav.read_bytes()).hexdigest())
            words = [[line["text"], 0.1, 1.1]]
            clips[kind] = dict(wav=wav.name, seconds=1.3, speech=[0.1, 1.1], words=words, sha256=digest, checks={})
        r = dict(id=line["id"], speaker=line["speaker"], text=line["text"], clips=clips)
        r |= dict(voice={"id": line["voice"]}, engine={}, licence={}, credit=None)
        record.write_text(json.dumps(r))
        return r, True

    def try_ahead(self, lines):
        pass

    def close(self):
        pass


def book(name, first="01-01", words="01-02"):
    one = [
        dict(speaker="minh", voice="m1", gap=0.5, text="Chào em!"),
        dict(speaker="lan", voice="f2", gap=0.5, text="“Dạ.”"),
    ]
    two = [dict(speaker="minh", voice="m1", gap=1.2, text="Chào em!")]
    return dict(
        name=name,
        target="vi",
        tracks=[
            dict(id=first, kind="talk", title="A talk", lines=one),
            dict(id=words, kind="words", title="Words", lines=two),
        ],
    )


def test_tracks_do_not_depend_on_the_book(monkeypatch=None):
    real, tracks.Maker = tracks.Maker, FalseMaker
    try:
        with tempfile.TemporaryDirectory() as d:
            out = pathlib.Path(d)
            quiet = lambda text: None  # noqa: E731
            assert tracks.make_tracks(book("vi-from-en"), out, say=quiet) == []
            files = {p.name: p.stat().st_mtime_ns for p in (out / "tracks/vi").iterdir()}
            assert len([n for n in files if n.endswith(".m4a")]) == 6
            tracks.make_tracks(book("vi-from-en-a1", first="02-05", words="02-06"), out, say=quiet)
            assert files == {p.name: p.stat().st_mtime_ns for p in (out / "tracks/vi").iterdir()}
            a, b = (json.loads((out / n / "index.json").read_text())["tracks"] for n in ("vi-from-en", "vi-from-en-a1"))
            assert a["01-01"]["id"] == b["02-05"]["id"] and a["01-02"]["id"] == b["02-06"]["id"]
            assert (out / "vi-from-en-a1/02-05.repeat.m4a").exists()
            cues = json.loads((out / "vi-from-en-a1/02-05.json").read_text())["cues"]
            assert [c["text"] for c in cues] == ["Chào em!", "“Dạ.”"]  # as the book shows it
            assert (out / "vi-from-en/01-01.m4a").samefile(out / "vi-from-en-a1/02-05.m4a")
            changed = book("vi-from-en-a1", first="02-05", words="02-06")
            changed["tracks"][0]["kind"] = "exercise"  # only the natural sound, so the old versions must go
            tracks.make_tracks(changed, out, say=quiet)
            assert sorted(p.name for p in (out / "vi-from-en-a1").glob("02-05*")) == ["02-05.json", "02-05.m4a"]
    finally:
        tracks.Maker = real


def test_the_voice_does_not_say_what_is_for_the_reader():
    line = tracks.clip_line(dict(speaker="nora", text="“nín (my)”"), "sjn", "sjn-f1")
    assert line["text"] == "nín"


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok  ", name)
