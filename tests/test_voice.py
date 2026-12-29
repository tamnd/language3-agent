"""Each planted fault in a clip is found, a good clip passes, and a check that did not run never says `pass`."""

import functools
import hashlib
import json
import math
import re
import shlex
import shutil
import struct
import sys
import wave

import pytest
import yaml
from test_check import COURSES, UNIT
from test_new import edit

from lhb.__main__ import main
from lhb.sound import SoundError, measure
from lhb.text import Rules
from lhb.voice import LIMITS, Line, distance, error_rate, letters

RATE = 8000
SENTENCE, THANKS = "vi-a1-u03-s01-s-f1", "vi-a1-u03-s02-s-f1"
CLIPS = {"vi.w.tra-s-f1": "trà", "vi.w.cho-s-f1": "cho", "vi.w.em-s-f1": "em", "vi.w.cam-on-s-f1": "cảm ơn",
         SENTENCE: "Cho em trà.", THANKS: "Cảm ơn em."}
NEW_TEXT = ('"Cảm ơn em.", words: [cảm ơn, em]', '"Cảm ơn.", words: [cảm ơn]')
SPEAKER = {"id": "s-f1", "lang": "vi", "kind": "synthetic", "engine": "test@1", "licence": "CC-BY-4.0"}

# An engine: it copies the clip that the test prepared, and writes down what it got.
ENGINE = """
import json, pathlib, shutil, sys
here = pathlib.Path(sys.argv[1])
for row in sys.stdin:
    r = json.loads(row)
    with (here / "asked.jsonl").open("a", encoding="utf-8") as f:
        f.write(row)
    clip = here / "clips" / pathlib.Path(r["out"]).name
    if clip.exists():
        shutil.copy(clip, r["out"])
"""
RECOGNISER = """
import json, pathlib, sys
heard = json.loads((pathlib.Path(sys.argv[1]) / "heard.json").read_text(encoding="utf-8"))
for row in sys.stdin:
    file = json.loads(row)["file"]
    name = pathlib.Path(file).stem
    if name in heard:
        print(json.dumps({"file": file, "text": heard[name], "engine": "ear@1"}))
"""


def silence(seconds):
    return [0.0] * round(RATE * seconds)


@functools.cache
def speech(text):
    """A sound with the length and the shape of speech: one soft beat for each three letters."""
    out = []
    for _ in range(max(1, round(letters(text) / 3))):
        size = round(RATE * 0.2)
        out += [0.2 * math.sin(math.pi * i / size) ** 0.5
                * (math.sin(2 * math.pi * 180 * i / RATE) + 0.5 * math.sin(2 * math.pi * 540 * i / RATE))
                for i in range(size)] + silence(0.04)
    return out


def save(path, sound, width=2):
    top = 2 ** (8 * width - 1) - 1
    whole = [round(max(-1, min(1, x)) * top) for x in sound]
    data = struct.pack(f"<{len(whole)}h", *whole) if width == 2 else b"".join(
        x.to_bytes(width, "little", signed=True) for x in whole)
    with wave.open(str(path), "wb") as w:
        w.setparams((1, width, RATE, 0, "NONE", ""))
        w.writeframes(data)
    return path


def good(text):
    return [*silence(0.1), *speech(text), *silence(0.1)]


class Studio:
    """A small course, an engine and a recogniser."""

    def __init__(self, path, capsys):
        self.path, self.capsys = path, capsys
        self.root = shutil.copytree(COURSES, path / "courses")
        self.folder = path / "audio/vi/a1-u03"
        (path / "clips").mkdir()
        for name, text in CLIPS.items():
            self.clip(name, good(text))
        self.heard(CLIPS)
        self.speaker()
        for name, code in (("engine", ENGINE), ("recogniser", RECOGNISER)):
            (path / f"{name}.py").write_text(code, encoding="utf-8")

    def clip(self, name, sound):
        return save(self.path / "clips" / f"{name}.wav", sound)

    def heard(self, texts):
        (self.path / "heard.json").write_text(json.dumps(texts), encoding="utf-8")

    def speaker(self, **more):
        values = {k: v for k, v in {**SPEAKER, **more}.items() if v is not None}
        (self.path / "voice.yaml").write_text(yaml.safe_dump(values), encoding="utf-8")

    def command(self, name):
        return shlex.join([sys.executable, str(self.path / f"{name}.py"), str(self.path)])

    def run(self, *what, status=0):
        """Run `lhb voice` with the named programs, and give what it says."""
        more = [x for name in what for x in (f"--{name}", self.command(name))]
        args = ["--root", str(self.root), "voice", "vi", "a1-u03", "--voice", str(self.path / "voice.yaml"),
                "--out", str(self.path / "audio"), *more]
        assert main(args) == status
        printed = self.capsys.readouterr()
        return printed.out + printed.err

    def all(self, status=0):
        return self.run("engine", "recogniser", status=status)

    def asked(self):
        path = self.path / "asked.jsonl"
        rows = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        path.unlink(missing_ok=True)
        return [json.loads(row) for row in rows]

    def records(self):
        found = yaml.safe_load((self.folder / "records.yaml").read_text(encoding="utf-8"))
        return {r["id"]: r for r in found}


@pytest.fixture
def studio(tmp_path, capsys):
    return Studio(tmp_path, capsys)


def test_the_list_has_each_word_and_each_sentence(studio):
    assert main(["--root", str(studio.root), "voice", "vi", "a1-u03"]) == 0
    assert studio.capsys.readouterr().out.splitlines() == [
        f"{name.removesuffix('-s-f1')}\t{text}" for name, text in CLIPS.items()]


def test_a_clip_that_the_unit_does_not_need_is_named_and_stays(studio):
    studio.all()
    path = studio.folder / "records.yaml"
    records = [*studio.records().values(), {**studio.records()["vi.w.em-s-f1"], "id": "vi.w.old-s-f1"}]
    path.write_text(yaml.safe_dump(records), encoding="utf-8")
    assert "vi.w.old-s-f1: the unit has no such line now" in studio.all(status=1)
    assert "vi.w.old-s-f1" in studio.records()


def test_good_clips_pass_and_each_has_a_record(studio):
    assert studio.all().splitlines() == [
        "6 clips, 6 of them new, 0 faults", "the check `recognised` did not run for 4 clips"]
    records = studio.records()
    assert {i: r["text"] for i, r in records.items()} == CLIPS
    for name, r in records.items():
        assert (r["voice"], r["engine"], r["licence"], r["lang"]) == ("s-f1", "test@1", "CC-BY-4.0", "vi")
        assert re.fullmatch(r"\d{4}-\d\d-\d\d", r["made"])
        assert r["sha256"] == hashlib.sha256((studio.folder / f"{name}.wav").read_bytes()).hexdigest()
        assert {k: v for k, v in r["checks"].items() if k != "recognised"} == {
            "length": "pass", "silence": "pass", "loudness": "pass", "ends": "pass"}
        # A recogniser is often wrong about one short word, so the check does not run for it.
        assert (r["checks"]["recognised"], r["heard"], r["recogniser"], r["listener"]) == (
            ("pass", CLIPS[name], "ear@1", None) if name in (SENTENCE, THANKS) else ("not run", None, None, None))


def test_the_engine_gets_the_text_the_language_the_variety_and_the_voice(studio):
    studio.speaker(variety="south")
    studio.all()
    asked = {r["text"]: r for r in studio.asked()}
    r = asked["Cho em trà."]
    assert (r["lang"], r["variety"], r["voice"], r["readings"]) == ("vi", "south", "s-f1", {})
    assert r["out"].endswith(f"/{SENTENCE}.wav")


def test_a_voice_says_the_text_of_its_variety(studio):
    edit(studio.root / UNIT, ("text: Cho em trà., words", "text: Cho em trà., varieties: {north: Em trà.}, words"))
    studio.speaker(variety="north")
    studio.heard({**CLIPS, SENTENCE: "Em trà."})
    assert "0 faults" in studio.all()
    assert studio.records()[SENTENCE]["text"] == "Em trà."


TALK = speech(CLIPS[SENTENCE])
EDGE = silence(0.1)
MIDDLE = round(RATE * 0.1)      # the middle of the first beat, where the sound is loud
FAULTS = {
    "too short": ([*EDGE, *TALK[:RATE // 10], *EDGE], "length"),
    "too long": ([*EDGE, *TALK * 8, *EDGE], "length"),
    "a long silence before": ([*silence(3), *TALK, *EDGE], "silence"),
    "a long silence after": ([*EDGE, *TALK, *silence(3)], "silence"),
    "a long silence inside": ([*EDGE, *TALK[:RATE // 2], *silence(3), *TALK[RATE // 2:], *EDGE], "silence"),
    "nothing": (silence(1), "silence"),
    "too quiet": ([x / 40 for x in good(CLIPS[SENTENCE])], "loudness"),
    "clipped": ([x * 12 for x in good(CLIPS[SENTENCE])], "loudness"),
    "clipped and then made quiet": ([max(-0.3, min(0.3, x * 4)) for x in good(CLIPS[SENTENCE])], "loudness"),
    "cut start": ([*TALK[MIDDLE:], *EDGE], "ends"),
    "cut end": ([*EDGE, *TALK[:-round(RATE * 0.14)]], "ends"),
}


@pytest.mark.parametrize("fault", FAULTS)
def test_a_planted_fault_is_found(studio, fault):
    sound, check = FAULTS[fault]
    studio.clip(SENTENCE, sound)
    assert f"{SENTENCE}: {check}: " in studio.all(status=1)
    records = studio.records()
    assert records.pop(SENTENCE)["checks"][check] == "fail"
    assert all("fail" not in r["checks"].values() for r in records.values())


def test_wrong_words_are_found(studio):
    studio.heard({**CLIPS, SENTENCE: "Anh uống cà phê."})
    said = studio.all(status=1)
    assert f'{SENTENCE}: recognised: the recogniser heard "Anh uống cà phê."' in said
    assert studio.records()[SENTENCE]["checks"] == {
        "length": "pass", "silence": "pass", "loudness": "pass", "ends": "pass", "recognised": "fail"}


def test_other_case_and_punctuation_are_not_wrong(studio):
    studio.heard({**CLIPS, SENTENCE: "cho em, trà"})
    assert "0 faults" in studio.all()


def test_the_nearest_reading_counts():
    rules = Rules({"spaces": "none", "fold": "NFC", "case": "ignore", "letters": {}})
    line = Line("x", "飲み物は", {"kana": ["のみもの", "は"], "roman": ["nomimono", "wa"]}, ())
    for heard in ("飲み物は。", "のみものは", "Nomimono wa"):
        assert error_rate(rules, line, heard) == 0
    assert error_rate(rules, line, "のみもの") == 0.2
    assert error_rate(rules, line, "") == 1


def test_without_a_recogniser_the_check_did_not_run(studio):
    said = studio.run("engine")
    assert "the check `recognised` did not run for 6 clips" in said
    assert {r["checks"]["recognised"] for r in studio.records().values()} == {"not run"}
    # A recogniser that says nothing about one clip is the same.
    studio.heard({k: v for k, v in CLIPS.items() if k != SENTENCE})
    assert "did not run for 5 clips" in studio.run("recogniser")
    assert studio.records()[SENTENCE]["checks"]["recognised"] == "not run"


def test_a_file_that_is_no_sound_passes_no_check(studio):
    (studio.path / "clips" / f"{SENTENCE}.wav").write_bytes(b"no sound")
    assert "is not a WAV file" in studio.all(status=1)
    assert "pass" not in studio.records()[SENTENCE]["checks"].values()


def test_a_second_run_makes_only_what_changed(studio):
    studio.all()
    studio.asked()
    path = studio.folder / "records.yaml"
    edit(path, *((f"made: '{r['made']}'", "made: '2026-01-01'") for r in studio.records().values()))
    before = path.read_bytes()
    assert "6 clips, 0 of them new" in studio.all()
    assert (studio.asked(), path.read_bytes()) == ([], before)
    # An earlier result of the recogniser stays, because the file and the text are the same.
    studio.run()
    assert path.read_bytes() == before

    edit(studio.root / UNIT, NEW_TEXT)
    studio.clip(THANKS, good("Cảm ơn."))
    studio.heard({**CLIPS, THANKS: "cảm ơn"})
    assert "6 clips, 1 of them new" in studio.all()
    assert [r["text"] for r in studio.asked()] == ["Cảm ơn."]
    studio.speaker(engine="test@2")
    assert "6 clips, 6 of them new" in studio.all()


def test_a_clip_with_a_fault_is_made_again(studio):
    studio.clip(SENTENCE, silence(1))
    studio.all(status=1)
    studio.asked()
    studio.clip(SENTENCE, good(CLIPS[SENTENCE]))
    assert "0 faults" in studio.all()
    assert [r["text"] for r in studio.asked()] == ["Cho em trà."]


def test_a_person_can_accept_a_clip_and_only_then_a_pack_takes_it(studio):
    def pack():
        return main(["--root", str(studio.root), "pack", "vi-from-en", "--preview", "--audio",
                     str(studio.path / "audio"), "--out", str(studio.path / "packs")])

    studio.heard({**CLIPS, SENTENCE: "Chăm trả"})
    studio.all(status=1)
    assert pack() == 2
    said = studio.capsys.readouterr().err
    assert f"`{SENTENCE}` failed a check (recognised), and the record has no `listener`" in said
    path = studio.folder / "records.yaml"
    text = path.read_text(encoding="utf-8")
    start = text.index(f"id: {SENTENCE}")
    path.write_text(text[:start] + text[start:].replace("listener: null", "listener: Tester", 1), encoding="utf-8")
    studio.asked()
    assert f"a person accepts: {SENTENCE}: recognised" in studio.all()
    assert studio.asked() == []
    assert studio.records()[SENTENCE]["listener"] == "Tester"
    assert pack() == 0


def test_the_clips_of_another_voice_stay(studio):
    studio.all()
    for name, text in CLIPS.items():
        studio.clip(name.replace("s-f1", "s-m1"), good(text))
    studio.speaker(id="s-m1")
    studio.run("engine")
    assert len(studio.records()) == 12
    assert studio.records()[SENTENCE]["voice"] == "s-f1"


def test_the_clips_of_a_person(studio):
    studio.speaker(id="p-an", kind="person", engine=None, release="release-7", made="2026-11-30")
    studio.folder.mkdir(parents=True)
    for name, text in CLIPS.items():
        save(studio.folder / f"{name.replace('s-f1', 'p-an')}.wav", good(text))
    studio.run()
    name = THANKS.replace("s-f1", "p-an")
    r = studio.records()[name]
    assert (r["kind"], r["release"], r["made"], r.get("engine")) == ("person", "release-7", "2026-11-30", None)
    assert "no engine can make the clips" in studio.run("engine", status=2)
    # The text is new and the clip is old: a person must speak again.
    edit(studio.root / UNIT, NEW_TEXT)
    assert f'{name}: the person said "Cảm ơn em."' in studio.run(status=1)
    assert studio.records()[name]["text"] == "Cảm ơn em."


def test_what_is_missing_or_strange_is_a_fault(studio):
    (studio.path / "clips" / f"{SENTENCE}.wav").unlink()
    assert f"{SENTENCE}: the engine wrote no clip" in studio.all(status=1)
    assert f"{SENTENCE}: there is no clip" in studio.run(status=1)
    save(studio.folder / f"{SENTENCE}.wav", good("trà"))
    assert f"{SENTENCE}: no record describes this clip" in studio.run(status=1)
    studio.clip(SENTENCE, good(CLIPS[SENTENCE]))
    assert "6 clips, 1 of them new, 0 faults" in studio.all()


@pytest.mark.parametrize(("more", "message"), [
    ({"lang": "en"}, "the voice speaks `en`"),
    ({"variety": "west"}, "`west` is not a variety"),
    ({"licence": None}, "'licence' is a required property"),
    ({"engine": None}, "'engine' is a required property"),
    ({"id": "../x"}, "id: '../x' does not match"),
    ({"command": "rm"}, "'command' was unexpected"),
])
def test_a_wrong_file_of_a_voice_stops_the_command(studio, more, message):
    studio.speaker(**more)
    assert message in studio.all(status=2)
    assert not studio.folder.exists()


def test_an_engine_that_fails_stops_the_command(studio):
    (studio.path / "engine.py").write_text("raise SystemExit(3)", encoding="utf-8")
    assert "the engine ended with the status 3" in studio.run("engine", status=2)
    assert not studio.folder.exists()


@pytest.mark.parametrize(("code", "message"), [
    ("raise SystemExit(3)", "the recogniser ended with the status 3"),
    ("print('Loading the model')", "it printed: Loading the model"),
])
def test_the_clips_stay_when_the_recogniser_fails(studio, code, message):
    (studio.path / "recogniser.py").write_text(code, encoding="utf-8")
    said = studio.all(status=1)
    assert message in said and "6 clips, 6 of them new, 1 faults" in said
    assert {r["checks"]["recognised"] for r in studio.records().values()} == {"not run"}


def test_the_measures_of_a_clip(tmp_path):
    talk = [0.5 * math.sin(2 * math.pi * 200 * i / RATE) for i in range(RATE)]
    path = tmp_path / "a.wav"
    found = {}
    for width in (2, 3, 4):
        s = measure(save(path, [*silence(0.5), *talk, *silence(0.7), *talk, *silence(0.25)], width), 30)
        found[width] = s
        assert [round(x, 2) for x in (s.seconds, s.speech, s.before, s.gap, s.after)] == [3.45, 2, 0.5, 0.7, 0.25]
        assert (round(s.level, 1), round(s.peak, 1)) == (-9.0, -6.0)
        assert s.flat <= 2
    assert abs(found[2].level - found[4].level) < 0.01
    save(path, [*silence(0.5), 0.9, *silence(0.5), *talk, *silence(0.2)])
    assert round(measure(path, 30).before, 1) == 1.0      # one click is not speech
    with pytest.raises(SoundError, match="longer than 1 seconds"):
        measure(path, 30, longest=1)


def test_letters_and_distance():
    assert (letters("trà"), letters("cà phê"), letters("한국")) == (3, 5, 6)
    assert letters("25") == 2 * LIMITS["letters_in_a_digit"]["value"]
    assert (distance("", "abc"), distance("cat", "cart"), distance("same", "same")) == (3, 1, 0)


def test_each_limit_has_a_reason():
    assert all(set(x) == {"value", "why"} and len(x["why"]) > 20 for x in LIMITS.values())
