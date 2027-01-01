"""Tests of the clips, with a false engine and a false ear. They need ffmpeg and numpy, but no engine and no model."""

import json
import pathlib
import sys
import tempfile
from unittest import mock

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


def test_an_engine_with_batches_gets_many_lines_at_one_time():
    with tempfile.TemporaryDirectory() as d:
        m, got = maker(d), []
        m.reg["engines"][m.reg["voices"]["en-f1"]["engine"]]["batch"] = 2
        m.engines.say = lambda name, job: got.append([j["text"] for j in job["many"]])
        m.batch(LINES)
        assert got == [["Bye.", "One cup of tea."], ["Two cups of coffee."]]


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


def test_an_engine_can_have_no_more_takes():
    with tempfile.TemporaryDirectory() as d:
        m, n = maker(pathlib.Path(d)), []
        say = m.engines.say
        m.engines.say = lambda name, job: n.append(1) or (dict(ok=True, end=True) if len(n) > 1 else say(name, job))
        m.ear.listen = lambda x, language, text="", whole=False: ("no", [(" no", 0.0, 0.3)])
        line = dict(LINES[0], language="en")
        got = m.best(line, m.voice_of(line)[1], 1.0)
        assert got["takes"] == 1 and len(n) == 2


def test_the_shelf_gives_the_sound_of_another_computer():
    from l3audio.workers import qwen_worker

    with tempfile.TemporaryDirectory() as d:
        job = dict(language="zh", voice="vivian", text="你好。", take=1, out=str(pathlib.Path(d) / "out.wav"))
        with mock.patch.dict("os.environ", L3_QWEN_SHELF=d):
            assert qwen_worker.speak(job) == dict(ok=True, end=True)
            soundfile.write(qwen_worker.shelf(d, job), np.full(24000, 0.1), 24000, subtype="FLOAT")
            assert qwen_worker.speak(job)["seconds"] == 1.0
            assert qwen_worker.speak(dict(job, take=2)) == dict(ok=True, end=True)


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok  ", name)
