"""l3audio: make the clips and the dialogue tracks of the lessons.

make LINES.jsonl --out DIR             clips and records for each line
join --out DIR --language vi --ids a,b,c --name TRACK [--title T] [--gaps] [--slow]
tracks BOOK.json --out DIR             all tracks of a book, as the handbook lists them
pack BOOK.json --audio DIR --out DIR    one archive with the tracks of a book, and its row in audio.toml
audition LINES.jsonl --out DIR         a table that compares the voices
say                                    the engine command of `lhb voice`: lines on the standard input, WAV files out
check DIR                              look at the records again and at the files
"""

import argparse
import json
import pathlib
import sys
import time


def make(a):
    from .make import Maker, lines_of

    m = Maker(a.out, voices=a.voices, takes=a.takes, slow=not a.no_slow)
    bad = made = 0
    lines = [x for x in lines_of(a.lines) if not a.only or x["language"] in a.only.split(",")]
    for n, line in enumerate(lines, 1):
        start = time.time()
        if n % 40 == 1:
            m.try_ahead(lines[n - 1 : n + 39])
        try:
            r, new = m.make(line)
        except Exception as e:
            bad += 1
            print(f"{n}/{len(lines)} {line['id']} ERROR {type(e).__name__}: {e}", flush=True)
            if a.stop:
                raise
            continue
        made += new
        fails = [f"{k}.{c}" for k, clip in r["clips"].items() for c, v in clip["checks"].items() if v == "fail"]
        bad += bool(fails)
        c = r["clips"]["natural"]
        told = f"{n}/{len(lines)} {line['id']} {r['voice']['id']} {c['seconds']}s err={c.get('error')}"
        told += f" takes={c['takes']} {'made' if new else 'kept'} {time.time() - start:.0f}s "
        told += "FAIL " + ",".join(fails) if fails else "ok"
        print(told + (f" heard: {c['heard']}" if fails and c.get("heard") else ""), flush=True)
    m.close()
    print(f"lines {len(lines)}, made {made}, with a problem {bad}")
    return 1 if bad else 0


def join(a):
    from .join import join as run

    ids = a.ids.split(",") if a.ids else [json.loads(x)["id"] for x in open(a.lines) if x.strip()]
    r = run(
        a.out,
        a.language,
        ids,
        pathlib.Path(a.out) / a.name,
        title=a.title,
        clip="slow" if a.slow else "natural",
        gaps=a.gaps,
        chime=not a.no_chime,
        masters=a.out,
    )
    print(f"{a.name}: {r['seconds']} s, {r['lufs']} LUFS, {r['true_peak']} dBTP, speakers {r['speaker_lufs']}")
    return 0


def tracks(a):
    from .tracks import make_tracks

    return (
        1
        if make_tracks(
            a.book,
            a.out,
            a.only.split(",") if a.only else None,
            a.takes,
            a.voices,
            lambda x: print(x, flush=True),
            a.masters,
        )
        else 0
    )


def say(a):
    """`lhb voice --engine` sends {"text", "lang", "variety", "voice", "readings", "out"} for each line."""
    import shutil
    import tempfile

    from .make import Maker

    with tempfile.TemporaryDirectory() as d:
        m = Maker(d, voices=a.voices, slow=False)
        for n, row in enumerate(sys.stdin):
            if not row.strip():
                continue
            j = json.loads(row)
            line = dict(id=f"line-{n}", language=j["lang"], text=j["text"], speaker=j.get("speaker"))
            if j.get("voice") in m.reg["voices"]:
                line["voice"] = j["voice"]
            reading = j.get("readings") or {}
            if reading.get("kana"):
                line["reading"] = reading["kana"]
            r, _ = m.make(line)
            shutil.copyfile(pathlib.Path(d) / j["lang"] / r["clips"]["natural"]["wav"], j["out"])
        m.close()
    return 0


def pack(a):
    from .pack import pack as run

    name, size, seconds = run(a.book, a.audio, a.out)
    print(f"{name}: {size / 1e6:.1f} MB, {seconds / 60:.1f} minutes")
    return 0


def audition(a):
    from .audition import main as run

    run(a.lines, a.out, a.voices, a.json)
    return 0


def check(a):
    import hashlib

    from . import sound

    n = bad = 0
    for p in sorted(pathlib.Path(a.dir).glob("*/*.json")):
        r = json.loads(p.read_text())
        if "clips" not in r:
            continue
        for kind, c in r["clips"].items():
            n += 1
            wrong = [k for k, v in c["checks"].items() if v == "fail"]
            for f in ("wav", "m4a"):
                file = p.parent / c[f]
                if not file.exists() or hashlib.sha256(file.read_bytes()).hexdigest() != c["sha256"][f]:
                    wrong.append(f"{f} is not the file of the record")
            if not wrong:
                x = sound.read(p.parent / c["wav"])
                if abs(sound.voice_loudness(x) - c["lufs"]) > 0.1:
                    wrong.append("loudness")
            if wrong:
                bad += 1
                print(p.stem, kind, ", ".join(wrong))
    print(f"clips {n}, with a problem {bad}")
    return 1 if bad else 0


def main():
    p = argparse.ArgumentParser(
        prog="l3audio", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    s = p.add_subparsers(dest="command", required=True)
    m = s.add_parser("make")
    m.add_argument("lines")
    m.add_argument("--out", required=True)
    m.add_argument("--voices")
    m.add_argument("--takes", type=int, default=4)
    m.add_argument("--only", help="languages, as vi,en")
    m.add_argument("--no-slow", action="store_true")
    m.add_argument("--stop", action="store_true", help="stop at the first error")
    j = s.add_parser("join")
    j.add_argument("--out", required=True)
    j.add_argument("--language", required=True)
    j.add_argument("--ids")
    j.add_argument("--lines")
    j.add_argument("--name", required=True)
    j.add_argument("--title", default="")
    j.add_argument("--gaps", action="store_true")
    j.add_argument("--slow", action="store_true")
    j.add_argument("--no-chime", action="store_true")
    t = s.add_parser("tracks")
    t.add_argument("book")
    t.add_argument("--out", required=True)
    t.add_argument("--only", help="tracks or units, as 01-03,02")
    t.add_argument("--masters", action="store_true", help="also the WAV file of each track, in OUT/masters")
    t.add_argument("--takes", type=int, default=4)
    t.add_argument("--voices")
    y = s.add_parser("say")
    y.add_argument("--voices")
    k = s.add_parser("pack")
    k.add_argument("book")
    k.add_argument("--audio", required=True)
    k.add_argument("--out", required=True)
    v = s.add_parser("audition")
    v.add_argument("lines")
    v.add_argument("--out", required=True)
    v.add_argument("--voices", default="", help="voices, as vi-s-f1,vi-s-m1")
    v.add_argument("--json")
    c = s.add_parser("check")
    c.add_argument("dir")
    a = p.parse_args()
    commands = dict(make=make, join=join, tracks=tracks, pack=pack, say=say, audition=audition, check=check)
    return commands[a.command](a)


if __name__ == "__main__":
    sys.exit(main())
