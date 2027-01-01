"""Tests of the clips, with a false engine and a false ear. They need ffmpeg and numpy, but no engine and no model."""

import json
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import numpy as np
import soundfile
from l3audio import make, spelling

LINES = [
    dict(id="a", language="en", voice="en-f1", text="One cup of tea."),
    dict(id="b", language="en", voice="en-f1", text="Two cups of coffee."),
    dict(id="c", language="en", voice="en-f1", text="Bye."),
]


class Engine:
    """Each letter is a tenth of a second of sound."""

    def __init__(self):
        self.jobs = []

    def say(self, name, job):
        self.jobs.append((job["text"], job["take"], job["speed"]))
        t = np.arange(int(2400 * len(job["text"]) / job["speed"])) / 24000
        x = 0.1 * np.sin(2 * np.pi * 200 * t) * (0.5 + 0.5 * np.abs(np.sin(2 * np.pi * 2 * t)))
        soundfile.write(job["out"], np.concatenate([np.zeros(4800), x, np.zeros(4800)]), 24000, subtype="FLOAT")
        return dict(ok=True, phones=job["text"])

    def close(self):
        pass


class Ear:
    """It hears all right, but in a long look it does not understand the coffee."""

    def __init__(self):
        self.looks = []

    def listen(self, x, language, text="", whole=False):
        self.looks.append(text)
        pieces, at = [], 0.0
        for w in text.split():
            pieces.append((" " + w, at, at + len(w) / 10))
            at += (len(w) + 1) / 10 + (0.8 if w[-1] == "." else 0)
        return text.replace("coffee", "toffee") if "One" in text else text, pieces


def maker(folder):
    m = make.Maker(folder)
    m.engines, m.ear = Engine(), Ear()
    return m


def test_each_language_has_a_pace():
    assert set(make.SLOW) == set(make.FASTEST) >= set(spelling.VOICE)


def test_one_look_for_many_lines():
    with tempfile.TemporaryDirectory() as d:
        m = maker(d)
        m.look_ahead(LINES)
        assert m.ear.looks == ["One cup of tea. Two cups of coffee.", "One cup of tea."]  # natural, then slow
        looks = {}
        for line in LINES:
            r, new = m.make(line)
            assert new and r["clips"]["natural"]["error"] == 0
            looks[line["id"]] = r["clips"]["natural"]["look"]
        assert looks == dict(a="together", b="alone", c="alone")


def test_whisper_does_not_hear_latin_or_sindarin():
    with tempfile.TemporaryDirectory() as d:
        m = maker(d)
        m.look_ahead([dict(id="s", language="sjn", speaker="arwen", text="Mae govannen, mellon nín!")])
        assert m.ear.looks == [] and m.engines.jobs == [] and m.ahead == {}


def test_a_clip_is_made_one_time():
    with tempfile.TemporaryDirectory() as d:
        m = maker(d)
        first, new = m.make(LINES[0])
        jobs = len(m.engines.jobs)
        again, new_again = m.make(LINES[0])
        assert new and not new_again and first["key"] == again["key"] and len(m.engines.jobs) == jobs
        m.look_ahead(LINES[:1])
        assert len(m.engines.jobs) == jobs
        _, changed = m.make(dict(LINES[0], text="One cup of milk."))
        assert changed
        assert json.loads((pathlib.Path(d) / "en/a.json").read_text())["text"] == "One cup of milk."


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok  ", name)
