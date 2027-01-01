"""Measure the clips of a folder and print one table row for each voice.

python -m l3audio.measure DIR LINES.jsonl [--json OUT]
"""

import json
import pathlib
import re
import statistics as st
import sys

import numpy as np

from . import ear as hearing
from . import pitch, sound


def tones_of(line):
    """The tone of each syllable or character of the line as a voice must say it."""
    if line["language"] == "vi":
        return [(w, pitch.vi_tone(w)) for w in re.findall(r"[^\W\d_]+", line["text"])]
    from pypinyin import Style, lazy_pinyin

    text = re.sub(r"\W", "", line["text"])
    got = lazy_pinyin(text, style=Style.TONE3, neutral_tone_with_five=True, tone_sandhi=True)
    return [(c, p[-1]) for c, p in zip(text, got, strict=False)]


def tones(x, line, times):
    """[(tone, right shape?, contour)] of a clip."""
    want = tones_of(line)
    if len(times) != len(want):
        return []
    s = pitch.semitones(pitch.contour(x))
    out = []
    for (_w, tone), (_, a, b) in zip(want, times, strict=False):
        c = pitch.piece(s, a, b)
        if c is not None:
            good = pitch.vi_shape(tone, c) if line["language"] == "vi" else pitch.zh_shape(tone, c)
            out.append((tone, bool(good), [round(float(v), 2) for v in c]))
    return out


def tone_alone(x, line, middle):
    """Does a clip of one Chinese syllable have its tone?"""
    return pitch.zh_alone(tones_of(line)[0][1], pitch.contour(x), middle)


def accent_of(answer, f, cut=0.0):
    """How many steps between two beats of a Japanese clip go the way of the dictionary, and how many there are."""
    spans = {}
    for q in answer["sounds"]:
        if q[-1] >= 0:
            a, b = spans.get(q[-1], (q[2] - cut, q[3] - cut))
            spans[q[-1]] = (min(a, q[2] - cut), max(b, q[3] - cut))
    beats = [dict(b, start=spans[i][0], end=spans[i][1]) for i, b in enumerate(answer["beats"]) if i in spans]
    good, total, _ = pitch.accents(beats, pitch.semitones(f))
    return good, total


def main():
    folder, lines = pathlib.Path(sys.argv[1]), {}
    for row in open(sys.argv[2]):
        if row.strip():
            j = json.loads(row)
            lines[j["id"]] = j
    rows = {}
    for p in sorted(folder.glob("*/*.json")):
        r = json.loads(p.read_text())
        if "clips" not in r or r["id"] not in lines:
            continue
        line, c = lines[r["id"]], r["clips"]["natural"]
        x = sound.read(p.parent / c["wav"])
        d = rows.setdefault(
            (r["language"], r["engine"]["name"], r["voice"]["id"], r["voice"]["name"]),
            dict(error=[], pace=[], f0=[], tone=[], accent=[0, 0], lufs=[], clips=0, fails=[], seconds=0),
        )
        d["clips"] += 1
        d["seconds"] += c["seconds"]
        d["lufs"].append(c["lufs"])
        d["pace"].append(c["pace"])
        if "error" in c:
            d["error"].append((c["error"], len(hearing.units(line["text"], r["language"]))))
        d["fails"] += [k for k, v in c["checks"].items() if v == "fail"]
        f = pitch.contour(x)
        if (f > 0).any():
            d["f0"].append(float(np.median(f[f > 0])))
        if r["language"] in ("vi", "zh"):
            d["tone"] += tones(x, line, c["words"])
        if r.get("beats") and c.get("sounds"):
            g, t = accent_of(dict(sounds=c["sounds"], beats=r["beats"]), f)
            d["accent"][0] += g
            d["accent"][1] += t
    out = []
    heads = "Language|Engine|Voice|Clips|Error %|Pitch Hz|Pace|Tones or accents right|LUFS spread|Failed checks".split(
        "|"
    )
    print("| " + " | ".join(heads) + " |\n" + "|---" * len(heads) + "|")
    for (lang, engine, i, name), d in rows.items():
        n = sum(k for _, k in d["error"])
        err = 100 * sum(e * k for e, k in d["error"]) / n if n else None
        good = [g for t, g, _ in d["tone"] if t != "5"]
        tone = (
            f"{100 * sum(good) / len(good):.0f} % of {len(good)}"
            if good
            else f"{100 * d['accent'][0] / d['accent'][1]:.0f} % of {d['accent'][1]}"
            if d["accent"][1]
            else ""
        )
        per = {}
        for t, g, _ in d["tone"]:
            per.setdefault(t, []).append(g)
        f0 = st.median(d["f0"]) if d["f0"] else 0
        row = [lang, engine, f"{i} {name}", d["clips"], "" if err is None else f"{err:.1f}", f"{f0:.0f}"]
        row += [f"{st.mean(d['pace']):.1f}", tone, f"{max(d['lufs']) - min(d['lufs']):.1f}"]
        row.append(", ".join(sorted(set(d["fails"]))))
        print("| " + " | ".join(map(str, row)) + " |", flush=True)
        out.append(
            dict(
                language=lang,
                engine=engine,
                voice=i,
                name=name,
                clips=d["clips"],
                error=err,
                f0=f0,
                pace=st.mean(d["pace"]),
                tone=tone,
                per_tone={t: [sum(g), len(g)] for t, g in per.items()},
                contours=d["tone"],
                fails=d["fails"],
            )
        )
    if "--json" in sys.argv:
        pathlib.Path(sys.argv[sys.argv.index("--json") + 1]).write_text(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
