"""Pitch and length: does a voice make the tones, the accents and the long vowels that it must make?"""

import unicodedata

import numpy as np

STEP = 0.005


def contour(x48, low=65.0, high=420.0):
    """The pitch each 5 ms in Hz, 0 where there is no voice."""
    import pyworld
    import soxr

    x = soxr.resample(np.asarray(x48, dtype=np.float64), 48000, 16000)
    f, t = pyworld.harvest(x, 16000, f0_floor=low, f0_ceil=high, frame_period=STEP * 1000)
    return pyworld.stonemask(x, f, t, 16000)


def semitones(f):
    """Semitones around the middle of the voice in this clip. NaN where there is no voice."""
    on = f > 0
    out = np.full(len(f), np.nan)
    if on.any():
        out[on] = 12 * np.log2(f[on] / np.exp(np.median(np.log(f[on]))))
    return out


def piece(st, a, b, points=10):
    """The contour between two times as a fixed number of points, or None when too little of it is voiced."""
    v = st[max(int(a / STEP), 0) : int(b / STEP)]
    good = ~np.isnan(v)
    if good.sum() < 8 or good.mean() < 0.35:
        return None
    x = np.linspace(0, 1, len(v))
    lo, hi = x[good][0], x[good][-1]
    return np.interp(np.linspace(lo, hi, points), x[good], v[good])


# The number of the tone, from the written word.
VI_TONES = {"\u0300": "huyền", "\u0301": "sắc", "\u0309": "hỏi", "\u0303": "ngã", "\u0323": "nặng"}


def vi_tone(syllable):
    for c in unicodedata.normalize("NFD", syllable):
        if c in VI_TONES:
            return VI_TONES[c]
    return "ngang"


def vi_shape(tone, c):
    """True if the contour c (10 points, semitones) has the shape of a southern tone."""
    start, middle, end = c[:3].mean(), c[4:7].mean(), c[-2:].mean()
    move = end - start
    return {
        "ngang": abs(move) < 3.5 and abs(middle - (start + end) / 2) < 2.5,
        "huyền": move < -0.5 and end < 0.5,
        "sắc": move > 1.0 and end > 0,
        "hỏi": min(c[2:8]) < start and (end > min(c[2:8]) + 0.8),
        "ngã": min(c[1:8]) < start + 0.5 and (end > min(c[1:8]) + 0.8),
        "nặng": min(c) < -0.5 and c[3:].min() < start,
    }[tone]


# Where the middle of a single syllable lies, in semitones from the middle of the voice.
VI_PLACE = {"ngang": 1.5, "sắc": 3.0, "ngã": 1.0, "hỏi": -1.0, "huyền": -2.0, "nặng": -2.0}
ROOM = 3.5


def register(x48, text, language, middle):
    """How many semitones is the voice outside of its own place? 0 is good.

    An engine that rolls dice for each line can say one word with a much higher voice than the next. Then a low tone
    sounds high, and two lines of one person sound like two persons. `middle` is the usual pitch of the voice in Hz."""
    if not middle or language == "zh" and sum("\u4e00" <= c <= "\u9fff" for c in text) == 1:
        return 0.0  # a single Chinese syllable is high or low because of its tone, and zh_alone looks at that
    f = contour(x48)
    f = f[f > 0]
    if len(f) < 10:
        return 0.0
    words = text.split()
    place = VI_PLACE[vi_tone(words[0])] if language == "vi" and len(words) == 1 else 0.0
    return round(max(0.0, abs(12 * np.log2(float(np.median(f)) / middle) - place) - ROOM), 2)


def zh_shape(tone, c, final=False):
    start, middle, end = c[:2].mean(), c[4:6].mean(), c[-2:].mean()
    return {
        "1": abs(end - start) < 3.0 and c.mean() > -1.5,
        "2": c[-3:].max() - c[:6].min() > 1.2 and end > middle - 0.3,
        "3": c.min() < -1.5 and c.min() < start - 0.5,
        "4": start - end > 2.0 or c[:5].max() - end > 2.5,
        "5": True,
    }[tone]


def zh_alone(tone, f, middle):
    """True if a single Chinese syllable has its tone. `f` is the contour in Hz, `middle` the usual pitch of the voice.

    Without a neighbour only the place in the voice shows the third tone (low) and the first tone (high)."""
    on = np.where(f > 0)[0]
    if tone == "5":
        return True
    if len(on) < 16:
        return False
    run = max(np.split(on, np.where(np.diff(on) > 3)[0] + 1), key=len)  # a creak makes a hole and wild values after it
    if len(run) < 16:
        return False
    c = 12 * np.log2(np.interp(np.linspace(run[0], run[-1], 12), run, f[run]) / middle)[1:-1]
    top, low = c[:5].max(), c[1:9].min()
    return bool(
        {
            "1": abs(c[7:].mean() - c[:3].mean()) < 3 and c.mean() > 0.5 and np.ptp(c) < 5,
            "2": c[-3:].max() - c[:6].min() > 2.5 and c[-3:].max() > 1 and c[:3].mean() < c[-3:].mean(),
            "3": low < -1.5 and top < 4 and c[2:8].mean() < 0.5,
            "4": top > 1.5 and top - c[-4:].min() > 4.5,
        }[tone]
    )


def accents(beats, st):
    """Japanese: for each step between two beats of one phrase, does the pitch go the way of the dictionary?"""
    good = total = 0
    level = []
    for b in beats:
        v = st[int(b["start"] / STEP) : int(b["end"] / STEP) + 1]
        v = v[~np.isnan(v)]
        level.append(float(np.median(v)) if len(v) > 2 else None)
    for k in range(len(beats) - 1):
        a, b = beats[k], beats[k + 1]
        if a["word"] != b["word"] or a["high"] == b["high"]:
            continue
        if level[k] is None or level[k + 1] is None:
            # A beat without voice (as in ひと): look one beat farther.
            if (
                b["high"]
                or k + 2 >= len(beats)
                or beats[k + 2]["word"] != a["word"]
                or level[k] is None
                or level[k + 2] is None
            ):
                continue
            step = level[k + 2] - level[k]
        else:
            step = level[k + 1] - level[k]
        total += 1
        good += step > 0.3 if b["high"] else step < -0.3
    return good, total, level
