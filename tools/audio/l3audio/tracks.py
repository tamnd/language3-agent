"""Make the sound of a whole book from the list of its tracks.

The list is JSON: {"name": "vi-from-en", "target": "vi", "tracks": [{"id": "01-01", "kind": "talk", "title": "...",
"lines": [{"speaker", "voice", "text", "reading"?, "gap"}]}]}. The handbook makes it from its lessons (Book.tracks).
The voice is f1, f2, m1 and so on, as book.yaml gives it, and `slots` in voices.json says which voice of an engine
that is.

A clip and a track have an id that comes only from what is in them: the language, the voice, the text, the reading,
the gaps. So a book can move to another folder, get another name, or put a new track before an old one, and no sound
is made again, and two books that share a dialogue share its sound. OUT/tracks/<language>/<id>.m4a are the tracks.
OUT/<name of the book>/NN-NN.m4a are the same files under the numbers of the book, and OUT/<name of the book>/index.json
says which is which. So the handbook can use OUT as its folder `audio`.

A talk, words, sounds and a story also get NN-NN.slow.m4a and NN-NN.repeat.m4a, in which the learner says each line
again.
"""

import hashlib
import json
import os
import pathlib
import time

from .join import join
from .make import Maker
from .pack import voiced
from .phones import clean

LOOK = "2"  # change this when the way to join changes
SLOW = {"talk", "words", "story", "examples", "tones", "say", "pitch"}
REPEAT = SLOW
TITLE = {"talk", "story"}  # these tracks start with the short soft sound


def short(*parts):
    return hashlib.sha256("\0".join(parts).encode()).hexdigest()[:12]


def clip_line(line, language, voice):
    text, reading = clean(line["text"]), clean(line.get("reading"))
    out = dict(
        id=f"{voice}-{short(language, voice, text, reading)}",
        language=language,
        voice=voice,
        speaker=line["speaker"],
        text=text,
    )
    if reading:
        out["reading"] = reading
    return out


def voice_for(reg, language, line):
    """The voice of a line: the one of this person in `cast`, or else the place that book.yaml gives (f1, m2)."""
    name = reg["cast"].get(language, {}).get(line["speaker"]) or reg["slots"].get(language, {}).get(line.get("voice"))
    if not name:
        raise KeyError(f"voices.json has no voice {line.get('voice')} in {language} for {line['speaker']}")
    return name


def link(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    part.unlink(missing_ok=True)
    os.link(source, part)
    os.replace(part, target)
    part.unlink(missing_ok=True)  # when both names are the same file already, the system keeps both


def make_tracks(book, out, only=None, takes=4, voices=None, say=print, masters=False):
    book = json.loads(pathlib.Path(book).read_text()) if not isinstance(book, dict) else book
    language, out = book["target"], pathlib.Path(out)
    maker = Maker(out / "clips", voices=voices, takes=takes)
    folder = out / book.get("name", language)
    listed = folder / "index.json"
    index = json.loads(listed.read_text())["tracks"] if listed.exists() else {}
    now = {t["id"] for t in book["tracks"]}
    index = {k: v for k, v in index.items() if k in now}
    problems, count, start = [], 0, time.time()
    chosen = [t for t in book["tracks"] if not only or any(t["id"].startswith(x) for x in only)]
    chosen = [dict(t, lines=voiced(t)) for t in chosen]
    cut = [[clip_line(x, language, voice_for(maker.reg, language, x)) for x in t["lines"]] for t in chosen]
    seen = 0
    for n, t in enumerate(chosen):
        if n >= seen:  # the next tracks, up to about 40 lines
            some = []
            while seen < len(chosen) and len(some) < 40:
                some += cut[seen]
                seen += 1
            maker.try_ahead(some)
        lines, made = [], []
        for line, c in zip(t["lines"], cut[n], strict=True):
            r, new = maker.make(c)
            count += new
            bad = sorted(
                {f"{k}.{n}" for k, clip in r["clips"].items() for n, v in clip["checks"].items() if v == "fail"}
            )
            if bad:
                problems.append(
                    dict(
                        track=t["id"],
                        clip=c["id"],
                        text=c["text"],
                        checks=bad,
                        heard=r["clips"]["natural"].get("heard"),
                    )
                )
                heard = r["clips"]["natural"].get("heard")
                say(f"  look at {t['id']} {c['id']} {c['text']!r}: {', '.join(bad)}; heard {heard!r}")
            lines.append(dict(id=c["id"], speaker=line["speaker"], gap=line.get("gap"), text=line["text"]))
            made.append(r["clips"])
        kinds = [("", "natural", False)]
        if t["kind"] in SLOW:
            kinds.append((".slow", "slow", False))
        if t["kind"] in REPEAT:
            kinds.append((".repeat", "natural", True))
        title = t["title"] or t["id"]
        content = json.dumps(
            [LOOK, t["kind"], title, lines, [c[k]["sha256"]["wav"] for c in made for k in sorted(c)]],
            ensure_ascii=False,
            sort_keys=True,
        )
        ident = f"{language}-{short(content)}"
        entry = dict(id=ident, kind=t["kind"], title=title, files={})
        for ending, clip, gaps in kinds:
            place = out / "tracks" / language / (ident + ending)
            record = place.with_name(place.name + ".json")
            sound = place.with_name(place.name + ".m4a")
            if not (record.exists() and sound.exists()):
                join(
                    out / "clips",
                    language,
                    lines,
                    place,
                    title=title,
                    clip=clip,
                    gaps=gaps,
                    chime=t["kind"] in TITLE,
                    masters=out / "masters" / language if masters else None,
                    key=ident,
                )
            j = json.loads(record.read_text())
            entry["files"][ending.lstrip(".") or "natural"] = dict(
                file=t["id"] + ending + ".m4a", seconds=j["seconds"], sha256=j["sha256"]["m4a"]
            )
            link(sound, folder / (t["id"] + ending + ".m4a"))
            link(record, folder / (t["id"] + ending + ".json"))
        for ending in {".slow", ".repeat"} - {k[0] for k in kinds}:  # from a time when the track was of another kind
            for end in (".m4a", ".json"):
                (folder / (t["id"] + ending + end)).unlink(missing_ok=True)
        index[t["id"]] = entry
        seconds = entry["files"]["natural"]["seconds"]
        say(f"{t['id']} {t['kind']} {len(lines)} lines, {seconds:.0f} s of sound, {time.time() - start:.0f} s of work")
    maker.close()
    listed.parent.mkdir(parents=True, exist_ok=True)
    listed.write_text(
        json.dumps(
            dict(name=book.get("name", language), language=language, tracks=dict(sorted(index.items()))),
            ensure_ascii=False,
            indent=1,
        )
        + "\n"
    )
    say(f"tracks {len(chosen)}, new clips {count}, lines with a problem {len(problems)}")
    return problems
