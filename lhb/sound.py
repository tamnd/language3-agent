"""Measure a clip of speech: how long it is, how loud it is, and where the silence is. It knows no text and no language.

All levels are in dB below the loudest sound that the file can have (dBFS), so they are 0 or negative.
"""

import array
import dataclasses
import math
import sys
import wave

FRAME = 0.01        # seconds: a frame is shorter than one speech sound
RUN = 3             # frames: a click is shorter than this, and a speech sound is longer
SILENT = -120.0     # the level of a frame with only zeros


class SoundError(ValueError):
    pass


@dataclasses.dataclass(frozen=True)
class Sound:
    """What a clip is like. Times are in seconds."""

    seconds: float      # the length of the file
    speech: float       # from the first to the last sound, without the long gaps
    before: float       # the silence before the first sound
    after: float        # the silence after the last sound
    gap: float          # the longest silence inside
    level: float        # the mean level of the sounds
    peak: float         # the loudest moment
    flat: int           # the longest row of samples that stay at the loudest value
    first: float        # the level of the first frame of the file, against `level`
    last: float         # the level of the last frame of the file, against `level`


def samples(path, longest):
    """The samples of a WAV file with one channel, the loudest possible value, and the samples in one second."""
    try:
        with wave.open(str(path), "rb") as w:
            channels, width, rate, count = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
            if channels != 1 or width not in (2, 3, 4) or not 8000 <= rate <= 192000:
                raise SoundError(f"the clip has {channels} channels, {8 * width} bits and {rate} Hz, and it needs "
                                 "one channel, 16, 24 or 32 bits, and 8000 to 192000 Hz")
            if count > longest * rate:
                raise SoundError(f"the clip is longer than {longest} seconds")
            data = w.readframes(count)
    except (wave.Error, EOFError) as e:
        raise SoundError(f"the clip is not a WAV file with PCM samples ({e})") from None
    data = data[:len(data) - len(data) % width]
    if width == 3:
        wide = bytearray(len(data) // 3 * 4)
        for i in range(3):
            wide[i + 1::4] = data[i::3]
        data, width = bytes(wide), 4
    out = array.array({2: "h", 4: "i"}[width])
    if out.itemsize != width:
        raise SoundError("this computer cannot read samples of this size")
    out.frombytes(data)
    if sys.byteorder == "big":
        out.byteswap()
    return out, 1 << (8 * width - 1), rate


def level(frame, top):
    power = math.sumprod(frame, frame) / len(frame)
    return max(SILENT, 10 * math.log10(power / top**2)) if power else SILENT


def longest_flat(found, high):
    """The longest row of samples that stay at the highest or at the lowest value. Speech never stays there."""
    longest = row = before = 0
    for x in found:
        row = row + 1 if x == before and abs(x) >= high else 1
        before = x
        if abs(x) >= high and row > longest:
            longest = row
    return longest


def measure(path, quiet, longest=60):
    """Measure a file. A frame is silence when it is `quiet` dB or more below the loud parts of the same clip."""
    found, top, rate = samples(path, longest)
    size = max(1, round(rate * FRAME))
    levels = [level(found[i:i + size], top) for i in range(0, len(found) - size + 1, size)]
    if not levels:
        raise SoundError("the clip is empty")
    seconds, step = len(found) / rate, size / rate
    loud = sorted(levels)[int(0.95 * (len(levels) - 1))]
    high = max(max(found), -min(found))
    nothing = Sound(seconds, 0, seconds, 0, 0, SILENT, SILENT, 0, SILENT, SILENT)
    if loud <= SILENT:
        return nothing
    # The rows of frames that have a sound. A row that is too short is a click.
    rows, start = [], None
    for i, x in enumerate([*levels, SILENT * 2]):
        if x > loud - quiet:
            start = i if start is None else start
        elif start is not None:
            if i - start >= RUN:
                rows.append((start, i))
            start = None
    if not rows:
        return nothing
    gaps = [b[0] - a[1] for a, b in zip(rows, rows[1:], strict=False)]
    heard = [levels[i] for a, b in rows for i in range(a, b)]
    mean = 10 * math.log10(sum(10 ** (x / 10) for x in heard) / len(heard))
    return Sound(
        seconds=seconds, speech=len(heard) * step, before=rows[0][0] * step,
        after=seconds - rows[-1][1] * step, gap=max(gaps, default=0) * step, level=mean,
        peak=max(SILENT, 20 * math.log10(high / top)), flat=longest_flat(found, high),
        first=levels[0] - mean, last=level(found[-size:], top) - mean)
