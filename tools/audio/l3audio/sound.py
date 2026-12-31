"""Work on sound: loudness, limiter, ends of a clip, pace, files."""

import os
import pathlib
import subprocess

import numpy as np
from scipy.signal import lfilter, resample_poly

RATE = 48000
FFMPEG = os.environ.get("L3_FFMPEG", "ffmpeg")

# The two filters of ITU-R BS.1770-5 at 48 kHz.
SHELF = ([1.53512485958697, -2.69169618940638, 1.19839281085285], [1.0, -1.69065929318241, 0.73248077421585])
HIGH = ([1.0, -2.0, 1.0], [1.0, -1.99004745483398, 0.99007225036621])


def db(x):
    return 20 * np.log10(max(float(x), 1e-9))


def loudness(x):
    """The loudness in LUFS of one channel at 48 kHz, with both gates of BS.1770."""
    x = np.asarray(x, dtype=np.float64)
    if len(x) < int(0.4 * RATE):
        x = np.pad(x, (0, int(0.4 * RATE) - len(x)))
    y = lfilter(*HIGH, lfilter(*SHELF, x))
    size, step = int(0.4 * RATE), int(0.1 * RATE)
    total = np.concatenate([[0.0], np.cumsum(y * y)])
    starts = np.arange(0, len(y) - size + 1, step)
    power = (total[starts + size] - total[starts]) / size
    level = -0.691 + 10 * np.log10(np.maximum(power, 1e-12))
    keep = level > -70
    if not keep.any():
        return -99.0
    gate = -0.691 + 10 * np.log10(power[keep].mean()) - 10
    keep &= level > gate
    return float(-0.691 + 10 * np.log10(power[keep].mean()))


def voice_loudness(x):
    """The loudness of a clip.

    A single short word fills less than one block of BS.1770, so the measure would call it too soft. Then only the
    word itself counts, repeated to one second.
    """
    a, b = speech(x)
    if b - a >= 1.0:
        return loudness(x)
    part = np.asarray(x)[int(a * RATE) : int(b * RATE)]
    return loudness(np.tile(part, int(np.ceil(1.2 * RATE / max(len(part), 1)))))


def true_peak(x):
    """The peak between the samples too, in dBTP."""
    return db(np.abs(resample_poly(np.asarray(x, dtype=np.float64), 4, 1)).max()) if len(x) else -180.0


def limit(x, ceiling=-1.0, look=0.005, release=0.08):
    """A limiter that looks ahead. No sample and no point between two samples goes over the ceiling."""
    top = 10 ** ((ceiling - 0.05) / 20)
    up = np.abs(resample_poly(x, 4, 1))[: len(x) * 4].reshape(-1, 4).max(axis=1)
    need = np.minimum(1.0, top / np.maximum(up, 1e-9))
    if need.min() >= 1:
        return x
    n = int(look * RATE)
    from scipy.ndimage import minimum_filter1d

    low = minimum_filter1d(need, 2 * n + 1)
    # The gain goes back up slowly. One step is 8 samples: the smallest gain of a block counts for the whole block.
    step = 8
    blocks = np.pad(low, (0, -len(low) % step), mode="edge").reshape(-1, step).min(axis=1)
    a = float(np.exp(-step / (release * RATE)))
    g, gains = 1.0, []
    for w in blocks.tolist():
        g = 1 - (1 - g) * a
        if w < g:
            g = w
        gains.append(g)
    gain = np.repeat(gains, step)[: len(low)]
    window = np.hanning(2 * n + 1)
    window /= window.sum()
    smooth = np.convolve(np.pad(gain, n, mode="edge"), window, mode="valid")
    return x * np.minimum(smooth, 1.0)


def master(x, target=-16.0, ceiling=-1.0, measure=None):
    """Bring a sound to the target loudness and keep its peak below the ceiling."""
    y = np.asarray(x, dtype=np.float64)
    measure = measure or loudness
    if measure(y) < -70:
        return y
    gain = 0.0
    for _ in range(6):
        out = limit(y * 10 ** (gain / 20), ceiling)
        off = target - measure(out)
        if abs(off) < 0.05:
            break
        gain += off
        most = ceiling - true_peak(y) + 8  # the limiter takes at most 8 dB from a peak
        if gain > most:
            out = limit(y * 10 ** (most / 20), ceiling)
            break
    top = true_peak(out)
    if top > ceiling:
        out = out * 10 ** ((ceiling - top) / 20)
    return out


def to_rate(x, rate):
    x = np.asarray(x, dtype=np.float64)
    if x.ndim > 1:
        x = x.mean(axis=1)
    if rate != RATE:
        import soxr

        x = soxr.resample(x, rate, RATE, quality="VHQ")
    return x


def level(x, size=0.01):
    """The level in dB of each piece of 10 ms."""
    n = int(size * RATE)
    m = len(x) // n
    if not m:
        return np.array([-180.0])
    return 10 * np.log10(np.maximum((x[: m * n].reshape(m, n) ** 2).mean(axis=1), 1e-12))


def speech(x, below=38.0, floor=-62.0):
    """The start and the end of the speech in seconds. Soft sounds as h, f and s at the ends belong to it."""
    e = level(x)
    top = np.percentile(e, 95)
    on = np.flatnonzero(e > max(top - below, floor))
    if not len(on):
        return 0.0, len(x) / RATE
    return on[0] * 0.01, (on[-1] + 1) * 0.01


def frame(x, before=0.12, after=0.22):
    """Cut the silence at the ends, but never the speech.

    Return the sound, the time that was cut at the start, and how loud the raw ends were.
    """
    x = x - np.mean(x)
    a, b = speech(x)
    e = level(x)
    top = np.percentile(e, 95)
    ends = (float(e[0] - top), float(e[-1] - top))
    lead = min(a, 0.06)
    tail = min(len(x) / RATE - b, 0.10)
    piece = x[int((a - lead) * RATE) : int((b + tail) * RATE)].copy()
    for size, part in (
        (int(min(lead, 0.03) * RATE), slice(None)),
        (int(min(tail, 0.05) * RATE), slice(None, None, -1)),
    ):
        if size > 1:
            view = piece[part]
            view[:size] *= 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, size))
    front = int(round((before - lead) * RATE))
    back = int(round((after - tail) * RATE))
    out = np.concatenate([np.zeros(max(front, 0)), piece, np.zeros(max(back, 0))])
    return out, (a - lead) - max(front, 0) / RATE, ends


def stretch(x, tempo):
    """Change the pace and keep the pitch, with the WSOLA filter of ffmpeg. tempo 0.8 is slower."""
    if abs(tempo - 1) < 0.005:
        return x
    p = subprocess.run(
        [
            FFMPEG,
            "-v",
            "error",
            "-f",
            "f64le",
            "-ar",
            str(RATE),
            "-ac",
            "1",
            "-i",
            "-",
            "-af",
            f"atempo={tempo:.4f}",
            "-f",
            "f64le",
            "-ar",
            str(RATE),
            "-ac",
            "1",
            "-",
        ],
        input=np.asarray(x, dtype="<f8").tobytes(),
        capture_output=True,
        check=True,
    )
    return np.frombuffer(p.stdout, dtype="<f8").copy()


def pauses(x, words, extra, smallest=0.0):
    """Put more silence into the quiet places between words.

    `extra` gives seconds for the gap after the word with that number.
    """
    out, times, shift, last = [], [], 0.0, 0
    e = level(x)
    top = np.percentile(e, 95)
    for k, (w, a, b) in enumerate(words):
        times.append([w, round(a + shift, 3), round(b + shift, 3)])
        add = extra(k)
        if add <= 0 or k + 1 >= len(words):
            continue
        lo, hi = max(int((b - 0.04) * 100), 0), min(int((words[k + 1][1] + 0.05) * 100) + 1, len(e))
        if hi <= lo:
            continue
        q = lo + int(np.argmin(e[lo:hi]))
        if e[q] > top - 16 or q * 0.01 < last:
            continue  # the voice does not stop here: do not cut a sound in two
        at = int((q + 0.5) * 0.01 * RATE)
        piece = x[int(last * RATE) : at].copy()
        n = min(int(0.006 * RATE), len(piece))
        ramp = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, n))
        if last:
            piece[:n] *= ramp
        piece[-n:] *= ramp[::-1]
        out += [piece, np.zeros(int(add * RATE))]
        last = at / RATE
        shift += add
    tail = x[int(last * RATE) :].copy()
    if last:
        n = min(int(0.006 * RATE), len(tail))
        tail[:n] *= 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, n))
    out.append(tail)
    return np.concatenate(out), times


def write_wav(path, x):
    """48 kHz, one channel, 24 bit. Written to a new name first, so that a broken file never stays."""
    import soundfile

    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    soundfile.write(part, np.clip(x, -1, 1), RATE, subtype="PCM_24", format="WAV")
    os.replace(part, path)


def read(path):
    import soundfile

    x, rate = soundfile.read(path, dtype="float64")
    return to_rate(x, rate)


def decoded(path):
    """The samples of any sound file, as ffmpeg gives them to a player."""
    get = [FFMPEG, "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(RATE), "-f", "f32le", "-"]
    return np.frombuffer(subprocess.run(get, check=True, capture_output=True).stdout, dtype="<f4").astype(np.float64)


def write_m4a(wav, path, bits="64k", title="", ceiling=-1.0):
    """AAC from a WAV file. AAC changes the shape of the wave, so a peak can come out higher than it went in. Then the
    limiter takes a little more from the wave, and the encoder does it again. The answer is the peak of the file."""
    part = str(path) + ".part"
    more = ["-metadata", f"title={title}"] if title else []
    put = [FFMPEG, "-v", "error", "-y", "-i"]
    how = ["-c:a", "aac", "-b:a", bits, "-ac", "1", *more, "-movflags", "+faststart", "-f", "ipod", part]
    subprocess.run([*put, str(wav), *how], check=True)
    peak, lower = true_peak(decoded(part)), ceiling
    for _ in range(4):
        if peak <= ceiling:
            break
        lower -= peak - ceiling + 0.1
        softer = str(path) + ".part.wav"
        write_wav(softer, limit(read(wav), lower))
        subprocess.run([*put, softer, *how], check=True)
        os.remove(softer)
        peak = true_peak(decoded(part))
    os.replace(part, path)
    return peak


def soft_title(seconds=1.6):
    """A short soft sound for the start: two notes, a fifth, far below the voice."""
    t = np.arange(int(seconds * RATE)) / RATE
    out = np.zeros_like(t)
    for note, start, gain in ((392.00, 0.0, 1.0), (587.33, 0.16, 0.8)):
        s = np.maximum(t - start, 0)
        body = sum(a * np.sin(2 * np.pi * note * k * s) for k, a in ((1, 1.0), (1.0015, 0.5), (2, 0.18), (3, 0.05)))
        out += gain * body * (1 - np.exp(-s / 0.015)) * np.exp(-s / 0.42) * (t >= start)
    fade = int(0.25 * RATE)
    out[-fade:] *= 0.5 + 0.5 * np.cos(np.linspace(0, np.pi, fade))
    return out / np.abs(out).max()


STOPS, HISSES = set("ptkbdɡg"), set("sfʃʦʧ")


def no_vowel_after(x, rate, parts):
    """Take away the vowel that an engine puts after a stop or a hiss before a rest: est must not become esti.

    `parts` has for each such consonant (its letter, its planned start, its planned end, the start of the next sound or
    None), in seconds. Kokoro makes this vowel inside the planned time of the consonant, so the planned times do not
    show it. The wave does: the burst of a stop and the noise of a hiss are above 3 kHz, and the voice of a vowel is
    below 500 Hz. When the high part has lost 12 dB, or when the voice is louder than it, the consonant is over.
    """
    step = rate // 200
    n = len(x) // step
    wave, hertz = np.fft.rfft(x), np.fft.rfftfreq(len(x), 1 / rate)

    def level(low, top):
        y = np.fft.irfft(wave * ((hertz >= low) & (hertz < top)), len(x))
        return 20 * np.log10(np.sqrt(np.mean(y[: n * step].reshape(n, step) ** 2, axis=1)) + 1e-9)

    whole, high, voice = level(0, rate), level(3000, rate), level(100, 500)
    gain = np.ones(len(x))
    for letter, begin, end, after in parts:
        begin, end, voiced = int(begin * 200), int(end * 200), letter in "bdɡg"
        if letter in STOPS:
            shut = min(range(max(begin - 2, 0), min(begin + 20, n)), key=lambda k: whole[k], default=0)
            top = max(range(shut, min(shut + 12, n)), key=lambda k: high[k], default=shut)
            most = top + (5 if voiced else 9)  # a burst and its breath last less than 0.05 s
        else:
            top = max(range(max(begin, 0), min(max(end, begin + 6), n)), key=lambda k: high[k], default=0)
            most = end + 6
        most = min(most, n)
        over = (k for k in range(top + 2, most) if high[k] < high[top] - 12 or (not voiced and voice[k] > high[k]))
        first = next(over, most) * step
        last = len(x) if after is None else min(int((after - 0.03) * rate), len(x))  # the next word can start early
        fade = 3 * step
        if last - first > 2 * fade:
            gain[first:last] = 0
            gain[first : first + fade] = np.linspace(1, 0, fade)
            if after is not None:
                gain[last - fade : last] = np.linspace(0, 1, fade)
    return x * gain
