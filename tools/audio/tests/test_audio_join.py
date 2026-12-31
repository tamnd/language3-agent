"""Tests of the dialogue track, with clips made of tones. No engine and no model is needed."""

import json
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import numpy as np
from l3audio import sound
from l3audio.join import join


def clips(folder, language="xx"):
    d = pathlib.Path(folder) / language
    d.mkdir(parents=True)
    names = []
    for k, (speaker, pitch, gain, text) in enumerate(
        [("a", 220, 0.02, "One?"), ("b", 120, 0.6, "Two."), ("b", 120, 0.6, "Three."), ("a", 220, 0.02, "Four.")]
    ):
        t = np.arange(int(1.2 * sound.RATE)) / sound.RATE
        x = (
            gain
            * (np.sin(2 * np.pi * pitch * t) + 0.5 * np.sin(2 * np.pi * 3 * pitch * t))
            * (0.3 + 0.7 * np.abs(np.sin(2 * np.pi * 2 * t)))
        )
        y, _, _ = sound.frame(np.concatenate([np.zeros(9600), x, np.zeros(9600)]))
        y = sound.master(y)
        name = f"line{k}"
        sound.write_wav(d / f"{name}.wav", y)
        a, b = sound.speech(y)
        clip = dict(wav=f"{name}.wav", seconds=len(y) / sound.RATE, speech=[a, b], words=[[text, a, b]])
        json_ = dict(
            id=name, speaker=speaker, text=text, voice={}, engine={}, licence={}, credit=None, clips=dict(natural=clip)
        )
        (d / f"{name}.json").write_text(json.dumps(json_))
        names.append(name)
    return names


def test_track():
    with tempfile.TemporaryDirectory() as d:
        names = clips(d)
        r = join(d, "xx", names, pathlib.Path(d) / "track", title="Test", masters=d)
        assert abs(r["lufs"] + 16) < 0.3 and r["true_peak"] <= -0.95
        levels = list(r["speaker_lufs"].values())
        assert max(levels) - min(levels) < 1.0, levels
        y = sound.read(pathlib.Path(d) / "track.wav")
        cues = r["cues"]
        for p, q in zip(cues, cues[1:], strict=False):
            gap = q["start"] - p["end"]
            assert 0.35 < gap < 0.8, gap
            quiet = y[int((p["end"] + 0.05) * sound.RATE) : int((q["start"] - 0.05) * sound.RATE)]
            assert sound.level(quiet).max() < -60
        for c in cues:
            assert sound.level(y[int(c["start"] * sound.RATE) : int(c["end"] * sound.RATE)]).max() > -25
        g = join(d, "xx", names, pathlib.Path(d) / "gaps", gaps=True)
        for c in g["cues"]:
            a, b = c["repeat"]
            assert b - a >= 1.2 * (c["end"] - c["start"]) + 0.5


if __name__ == "__main__":
    test_track()
    print("ok   test_track")
