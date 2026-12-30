"""Join the clips of a dialogue to one track, and make a second track with gaps to repeat."""

import hashlib
import json
import pathlib
import tempfile

import numpy as np

from . import sound

TURN, SAME, AFTER_QUESTION = 0.62, 0.50, 0.48  # seconds of silence between two lines, from speech to speech


def load(folder, language, name, clip):
    record = json.loads((pathlib.Path(folder) / language / f"{name}.json").read_text())
    c = record["clips"][clip]
    return record, c, sound.read(pathlib.Path(folder) / language / c["wav"])


def natural_gap(before, after, given=None):
    """The silence between two lines. A given gap of 0.8 s or more is for the learner, and it stays as it is."""
    if given and given >= 0.8:
        return given
    base = (
        SAME
        if before["speaker"] == after["speaker"]
        else AFTER_QUESTION
        if before["text"].rstrip()[-1:] in "?？"
        else TURN
    )
    wave = int(hashlib.sha256((before["id"] + after["id"]).encode()).hexdigest()[:4], 16) / 65535
    return base + 0.16 * (wave - 0.5)  # people do not wait the same time each time


def join(
    folder, language, lines, out, title="", clip="natural", gaps=False, chime=True, target=-16.0, masters=None, key=None
):
    """Write out.m4a and out.json. A line is the id of a clip, or {"id", "speaker"?, "gap"?, "text"?} with a gap in
    seconds after it and the text as the book shows it.

    With gaps, a silence follows each line in which the learner says it again. With masters, a WAV file goes to that
    folder.
    """
    parts, cues, now = [], [], 0.0

    def add(x):
        nonlocal now
        parts.append(x)
        now += len(x) / sound.RATE

    if chime:
        add(np.zeros(int(0.15 * sound.RATE)))
        add(sound.soft_title() * 10 ** (-23 / 20))
        add(np.zeros(int(0.25 * sound.RATE)))
    lines = [dict(id=x) if isinstance(x, str) else x for x in lines]
    items = []
    for line in lines:
        record, c, x = load(folder, language, line["id"], clip)
        items.append(
            (
                dict(
                    record,
                    speaker=line.get("speaker") or record["speaker"],
                    gap=line.get("gap"),
                    shown=line.get("text"),
                ),
                c,
                x,
            )
        )
    for k, (record, c, x) in enumerate(items):
        a, b = c["speech"]
        words = [[w, round(now + p, 3), round(now + q, 3)] for w, p, q in c["words"]]
        cues.append(
            dict(
                id=record["id"],
                speaker=record["speaker"],
                text=record.get("shown") or record["text"],
                start=round(now + a, 3),
                end=round(now + b, 3),
                words=words,
            )
        )
        add(x)
        tail = c["seconds"] - b
        if gaps:
            rest = max(1.25 * (b - a) + 0.7, 1.8)
            cues[-1]["repeat"] = [round(now, 3), round(now + rest, 3)]
            add(np.zeros(int(rest * sound.RATE)))
        elif k + 1 < len(items):
            lead = items[k + 1][1]["speech"][0]
            gap = natural_gap(record, items[k + 1][0], record["gap"]) * (1.25 if clip == "slow" else 1)
            add(np.zeros(int(max(gap - tail - lead, 0) * sound.RATE)))
    add(np.zeros(int(0.5 * sound.RATE)))
    y = sound.master(np.concatenate(parts), target)
    out = pathlib.Path(out)

    def named(folder, ending):
        return folder / (out.name + ending)  # a name such as 01-02.slow keeps its point

    m4a = named(out.parent, ".m4a")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as d:
        wav = named(pathlib.Path(masters or d), ".wav")
        wav.parent.mkdir(parents=True, exist_ok=True)
        sound.write_wav(wav, y)
        sound.write_m4a(wav, m4a, title=title)
        y = sound.read(wav)
        files = [wav, m4a] if masters else [m4a]
        digests = {f.suffix[1:]: hashlib.sha256(f.read_bytes()).hexdigest() for f in files}
    speakers = {}
    for cue in cues:
        piece = y[int(cue["start"] * sound.RATE) : int(cue["end"] * sound.RATE)]
        speakers.setdefault(cue["speaker"], []).append(piece)
    levels = {s: round(sound.loudness(np.concatenate(p)), 2) for s, p in speakers.items()}
    voices = {}
    for record, _, _ in items:
        voices[record["speaker"]] = dict(
            voice=record["voice"], engine=record["engine"], licence=record["licence"], credit=record["credit"]
        )

    result = dict(
        title=title,
        language=language,
        clip=clip,
        gaps=gaps,
        seconds=round(len(y) / sound.RATE, 3),
        lufs=round(sound.loudness(y), 2),
        true_peak=round(sound.true_peak(y), 2),
        speaker_lufs=levels,
        speakers=voices,
        kind="synthetic",
        key=key,
        cues=cues,
        sha256=digests,
    )
    named(out.parent, ".json").write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n")
    return result
