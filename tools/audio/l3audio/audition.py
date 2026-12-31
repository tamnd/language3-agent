"""Compare the voices of one language with few and short looks of Whisper.

python -m l3audio audition LINES.jsonl --out DIR [--voices a,b] [--json FILE]

Each voice says each line one time, with no second chance. The clips of one voice go together into pieces of up to
28 s, so that Whisper looks one time at about ten lines. Prints one table row for each voice. The error is in words for
Vietnamese and English, in syllables for Chinese, in kana for Japanese, and in sounds for the other languages.
"""

import json
import pathlib
import statistics as st

import numpy as np

from . import ear as hearing
from . import make, measure, pitch, sound


def listen(maker, language, group):
    """The error of a group in letters, the number of its letters, and the times of the words of each clip."""
    quiet = np.zeros(int(make.REST * sound.RATE))
    x = np.concatenate([np.concatenate([c["x"], quiet]) for c in group])
    text = " ".join(make.spoken(c["line"]) for c in group)
    if language in ("zh", "ja"):
        text = "".join(make.spoken(c["line"]) for c in group)
    maker.ear = maker.ear or hearing.open_ear()
    heard, found = maker.ear.listen(x, language, text)
    words = hearing.words_of(text, found, language)
    at = 0.0
    for c in group:
        seconds = len(c["x"]) / sound.RATE
        c["words"] = [[w, a - at, b - at] for w, a, b in words if at - 0.1 <= (a + b) / 2 < at + seconds + 0.1]
        at += seconds + make.REST
    n = len(hearing.units(text, language))
    return hearing.error(text, heard, language) * n, n, heard


def row(maker, name, lines):
    voice = maker.reg["voices"][name]
    maker.design(voice)
    clips = []
    for line in lines:
        got = maker.raw(line, voice, 0, float(voice.get("speed", 1.0)))
        clips.append(dict(got, line=line))
    language = voice["language"]
    out = dict(voice=name, name=voice["voice"], engine=voice["engine"], language=language, clips=len(clips))
    pace, f0, good, count, accent = [], [], 0, 0, [0, 0]
    for c in clips:
        a, b = sound.speech(c["x"])
        pace.append(make.pace(make.spoken(c["line"]), language, b - a))
        f = pitch.contour(c["x"])
        if (f > 0).any():
            f0.append(float(np.median(f[f > 0])))
        if c["answer"].get("beats"):
            g, t = measure.accent_of(c["answer"], f, c["cut"])
            accent = [accent[0] + g, accent[1] + t]
    out.update(pace=round(st.mean(pace), 1), pitch=round(st.median(f0)), spread=[round(v) for v in f0])
    if language in make.HEARS:
        wrong = letters = 0
        out["heard"] = []
        for group in make.groups(clips, lambda c: len(c["x"]) / sound.RATE + make.REST):
            e, n, heard = listen(maker, language, group)
            wrong, letters = wrong + e, letters + n
            out["heard"].append(heard)
        out["error"] = round(100 * wrong / letters, 1)
    else:
        wrong = letters = 0
        out["heard"] = []
        for c in clips:
            heard = maker.listen_to_sounds(c["x"], c["line"])
            e, n = hearing.sound_error(c["answer"]["phones"], heard)
            wrong, letters = wrong + e, letters + n
            out["heard"].append([c["answer"]["phones"], heard])
        out["error"] = round(100 * wrong / letters, 1)
    if language in ("vi", "zh"):
        per = {}
        for c in clips:
            if c["answer"].get("signs"):
                c["words"] = [[w, a - c["cut"], b - c["cut"]] for w, a, b in c["answer"]["signs"]]
            for tone, right, _ in measure.tones(c["x"], c["line"], c["words"]):
                per.setdefault(tone, []).append(right)
        out["per_tone"] = {t: [sum(v), len(v)] for t, v in sorted(per.items())}
        good = sum(sum(v) for t, v in per.items() if t != "5")
        count = sum(len(v) for t, v in per.items() if t != "5")
    elif accent[1]:
        good, count = accent
    if count:
        out["shape"] = [good, count]
    return clips, out


def main(path, out, voices="", report=None):
    maker = make.Maker(out)
    lines = {}
    for line in make.lines_of(path):
        lines.setdefault(line["language"], []).append(line)
    wanted = [v for v in voices.split(",") if v] or [
        v for v, d in maker.reg["voices"].items() if d["language"] in lines
    ]
    heads = ["Voice", "Name", "Engine", "Clips", "Error %", "Tones or accents right", "Pitch Hz", "Pace"]
    print("| " + " | ".join(heads) + " |\n" + "|---" * len(heads) + "|", flush=True)
    rows = []
    for name in wanted:
        clips, r = row(maker, name, lines[maker.reg["voices"][name]["language"]])
        folder = pathlib.Path(out) / name
        folder.mkdir(parents=True, exist_ok=True)
        for c in clips:
            sound.write_wav(folder / f"{c['line']['id']}.wav", sound.master(c["x"]))
        shape = f"{100 * r['shape'][0] / r['shape'][1]:.0f} % of {r['shape'][1]}" if r.get("shape") else ""
        cells = [name, r["name"], r["engine"], r["clips"], r.get("error", ""), shape, r["pitch"], r["pace"]]
        print("| " + " | ".join(map(str, cells)) + " |", flush=True)
        rows.append(r)
        if report:
            pathlib.Path(report).write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n")
    maker.close()
