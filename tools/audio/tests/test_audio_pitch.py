"""Tests of the pitch: does a single Chinese syllable have its tone?"""

import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

np = pytest.importorskip("numpy")

from l3audio import pitch  # noqa: E402


def contour(*semitones, middle=200.0):
    """A pitch of 400 ms that goes through these places, in semitones from the middle of the voice."""
    line = np.interp(np.linspace(0, 1, 80), np.linspace(0, 1, len(semitones)), semitones)
    return np.concatenate([np.zeros(20), middle * 2 ** (line / 12), np.zeros(20)])


SHAPES = {"1": (5, 5, 5), "2": (-1, 0, 5), "3": (-1, -6, -5), "4": (7, 3, -5)}


@pytest.mark.parametrize("tone", SHAPES)
def test_a_tone_has_only_its_own_shape(tone):
    right = {t for t in SHAPES if pitch.zh_alone(t, contour(*SHAPES[tone]), 200.0)}
    assert right == {tone}


def test_a_third_tone_may_rise_at_its_end():
    assert pitch.zh_alone("3", contour(-1, -6, -5, 1), 200.0)


def test_the_neutral_tone_has_no_shape_and_a_sound_without_voice_has_no_tone():
    assert pitch.zh_alone("5", contour(0, -2, -4), 200.0)
    assert not pitch.zh_alone("1", np.zeros(100), 200.0)


def test_one_chinese_syllable_may_be_low_but_a_line_may_not(monkeypatch):
    low = contour(-7, -7)  # the third tone of a voice that is usually at 200 Hz
    monkeypatch.setattr(pitch, "contour", lambda x: low)
    assert pitch.register(None, "马。", "zh", 200.0) == 0
    assert pitch.register(None, "我吃粉。", "zh", 200.0) > 3
