"""Tests of the sound code. ffmpeg is the second opinion on loudness."""

import pathlib
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import numpy as np
from l3audio import sound


def voice(seconds=2.0, seed=1):
    """Noise and tones in the rhythm of syllables, with silence at both ends."""
    rng = np.random.default_rng(seed)
    t = np.arange(int(seconds * sound.RATE)) / sound.RATE
    x = (np.sin(2 * np.pi * 180 * t) + 0.4 * np.sin(2 * np.pi * 540 * t) + 0.1 * rng.normal(size=len(t))) * (
        0.15 + 0.85 * np.abs(np.sin(2 * np.pi * 2.2 * t))
    )
    return np.concatenate([np.zeros(24000), 0.2 * x, np.zeros(24000)])


def ebur128(path):
    out = subprocess.run(
        [sound.FFMPEG, "-nostats", "-i", str(path), "-af", "ebur128=peak=true", "-f", "null", "-"],
        capture_output=True,
        text=True,
    ).stderr
    end = out[out.rindex("Summary") :]
    return float(re.search(r"I:\s+(-?[\d.]+)", end).group(1)), float(re.search(r"Peak:\s+(-?[\d.]+)", end).group(1))


def test_loudness_and_peak():
    with tempfile.TemporaryDirectory() as d:
        for gain in (0.05, 0.5, 3.0):
            y = sound.master(voice() * gain)
            p = pathlib.Path(d) / "a.wav"
            sound.write_wav(p, y)
            i, peak = ebur128(p)
            assert abs(i + 16) < 0.3, i
            assert peak <= -0.9, peak
            assert abs(sound.loudness(y) + 16) < 0.15


def test_limiter_holds_a_spike():
    x = voice()
    x[60000:60020] = 5
    y = sound.master(x)
    assert sound.true_peak(y) <= -0.99, sound.true_peak(y)


def test_frame_keeps_all_speech():
    x = voice()
    y, shift, ends = sound.frame(x)
    a, b = sound.speech(y)
    p, q = sound.speech(x)
    assert abs((b - a) - (q - p)) <= 0.03
    assert abs(a - 0.12) < 0.02 and abs(len(y) / sound.RATE - b - 0.22) < 0.03
    assert abs((p - shift) - a) < 0.02
    assert max(ends) < -30


def test_a_cut_clip_is_seen():
    _, _, ends = sound.frame(voice()[24000 + 5000 :])
    assert ends[0] > -12


def test_pauses_only_in_quiet_places():
    a, gap, b = voice()[24000:-24000], np.zeros(2400), voice()[24000:-24000]
    x = np.concatenate([a, gap, b])
    words = [["a", 0.0, 2.0], ["b", 2.05, 4.05]]
    y, times = sound.pauses(x, words, lambda k: 0.3)
    assert abs(len(y) - len(x) - 0.3 * sound.RATE) < 10 and abs(times[1][1] - 2.35) < 0.01
    y, times = sound.pauses(np.concatenate([a, a]), [["a", 0, 1.1], ["b", 1.1, 4]], lambda k: 0.3)
    assert len(y) == 2 * len(a) and times[1][1] == 1.1


def test_stretch():
    x = voice()
    assert abs(len(sound.stretch(x, 0.8)) / len(x) - 1.25) < 0.02


if __name__ == "__main__":
    bad = 0
    for name, f in list(globals().items()):
        if name.startswith("test_"):
            try:
                f()
                print("ok  ", name)
            except AssertionError as e:
                bad += 1
                print("FAIL", name, e)
    sys.exit(bad)


def test_the_file_of_the_reader_keeps_the_ceiling(tmp_path):
    # Short loud bursts: AAC makes their peaks higher than in the WAV file.
    rng = np.random.default_rng(7)
    x = rng.standard_normal(sound.RATE * 3) * np.repeat(rng.random(60) > 0.5, sound.RATE // 20) * 0.5
    wav, file = tmp_path / "a.wav", tmp_path / "a.m4a"
    sound.write_wav(wav, sound.limit(x))
    peak = sound.write_m4a(wav, file)
    assert abs(peak - sound.true_peak(sound.decoded(file))) < 0.01
    assert peak <= -1.0, peak
    assert sorted(p.name for p in tmp_path.iterdir()) == ["a.m4a", "a.wav"]


def last_consonant(letter, extra):
    """A vowel (0.2 s), a hiss (0.1 s), for a stop also a closure and a burst, and then a vowel nobody asked for."""
    rate = 24000
    rng = np.random.default_rng(2)

    def tone(seconds):
        t = np.arange(int(seconds * rate)) / rate
        return 0.3 * np.sin(2 * np.pi * 150 * t) + 0.1 * np.sin(2 * np.pi * 600 * t)

    def noise(seconds):
        x = rng.normal(size=int(seconds * rate))
        return 0.05 * np.diff(x, prepend=0)

    begin = 0.3 if letter == "t" else 0.2
    parts = [tone(0.2), noise(0.1)]
    if letter == "t":
        parts += [np.zeros(int(0.05 * rate)), noise(0.02)]
    end = sum(map(len, parts)) / rate
    return np.concatenate([*parts, tone(extra), np.zeros(rate // 5)]), rate, begin, end


def test_no_vowel_after_a_last_stop_or_hiss():
    for letter in "ts":
        x, rate, begin, end = last_consonant(letter, 0.1)
        y = sound.no_vowel_after(x, rate, [(letter, begin, end + 0.08, None)])
        n = int((end - 0.01) * rate)
        assert np.allclose(x[:n], y[:n]), "the consonant itself stays"
        assert np.abs(y[int((end + 0.03) * rate) :]).max() == 0, "the vowel is away"


def test_the_word_after_a_rest_stays():
    x, rate, begin, end = last_consonant("t", 0.0)
    x = np.concatenate([x, x])
    after = len(x) / 2 / rate
    y = sound.no_vowel_after(x, rate, [("t", begin, end, after)])
    n = int((after - 0.03) * rate)
    assert np.allclose(x[n:], y[n:])
