"""Tests of voices.json. Only Python is needed."""

import json
import pathlib

HOME = pathlib.Path(__file__).resolve().parents[1]
FREE = {"Apache-2.0", "MIT"}


def test_every_voice_of_the_books_exists():
    reg = json.loads((HOME / "voices.json").read_text())
    for language, slots in reg["slots"].items():
        assert {"f1", "f2", "f3", "m1", "m2"} <= set(slots), language
        for name in [*slots.values(), *reg["cast"].get(language, {}).values()]:
            assert reg["voices"][name]["language"] == language
            assert reg["voices"][name]["engine"] in reg["engines"]


def test_a_person_has_a_voice_of_the_books():
    """The cast comes before the slots, so an old voice in the cast would take the place of the new one."""
    reg = json.loads((HOME / "voices.json").read_text())
    for language, cast in reg["cast"].items():
        for person, name in cast.items():
            assert name in reg["slots"][language].values(), f"{language} {person}"


def test_every_engine_is_free():
    reg = json.loads((HOME / "voices.json").read_text())
    for name, engine in reg["engines"].items():
        assert set(engine["licence"].values()) <= FREE and engine["source"].startswith("https://"), name
        assert len(engine["revision"]) == 40, name
    for name, voice in reg["voices"].items():
        assert voice["credit"] and voice["sex"] in ("f", "m"), name


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok  ", name)
