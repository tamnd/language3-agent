#!/usr/bin/env python3
"""Show how often a recogniser is wrong about clips, and how far a wrong text is from the right one.

Give the folders that `lhb voice` wrote, or --clips and --heard with lines of JSON.
"""

import argparse
import collections
import dataclasses
import json
import pathlib
import sys

from lhb.data import Courses, find_root
from lhb.pack import RECORDS, listed
from lhb.text import Rules
from lhb.voice import LIMITS, Line, error_rate, letters, lines

STEPS = (.2, .25, .3, .35, .4, .5, .6)
PAIRS = 5000        # texts to compare with each other: more give the same picture and need minutes


@dataclasses.dataclass(frozen=True)
class Clip:
    lang: str
    kind: str       # word or sentence
    line: Line
    heard: str


def from_records(courses, folders):
    """The clips of the records that a recogniser heard."""
    for folder in folders:
        paths = sorted(folder.rglob(RECORDS))
        if not paths:
            raise ValueError(f"{folder} has no file {RECORDS}")
        for path in paths:
            unit = path.parent.name
            for r in listed(path.parent)[1]:
                if r.get("heard") is None or r["lang"] not in courses.languages:
                    continue
                # The unit has the other ways to write the text, as pinyin. An old record can have an old text.
                known = {}
                if unit in courses.languages[r["lang"]]["units"]:
                    known = {x.text: x for x in lines(courses, r["lang"], unit, r.get("variety"))}
                yield Clip(r["lang"], "word" if ".w." in r["id"] else "sentence",
                           known.get(r["text"], Line(r["id"], r["text"], {}, ())), r["heard"])


def from_lines(clips, heard):
    def read(path):
        return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]

    texts = {r["file"]: r["text"] for r in read(heard)}
    for r in read(clips):
        if r["file"] in texts:
            yield Clip(r["lang"], r.get("kind", "sentence"), Line(r["file"], r["text"], {}, ()), texts[r["file"]])


def above(rates):
    return "  ".join(f"{t:.2f}: {sum(r > t for r in rates)}" for t in STEPS)


def report(courses, clips, worst=5):
    groups = collections.defaultdict(list)
    for c in clips:
        groups[c.lang, c.kind].append(c)
    yield f"The limit `wrong_letters` is {LIMITS['wrong_letters']['value']}. The numbers count what is above a limit."
    for (lang, kind), found in sorted(groups.items()):
        rules = Rules(courses.languages[lang]["files"]["language"].data)
        rates = sorted(((error_rate(rules, c.line, c.heard), c) for c in found), key=lambda x: -x[0])
        yield f"\n{lang}, {kind}: {len(found)} clips"
        yield f"  the right text   {above([r for r, _ in rates])}"
        texts = {c.line.text: c.line for c in found}
        others = [(a, b) for a in texts.values() for b in texts if a.text != b]
        others = others[::len(others) // PAIRS + 1]
        if others:
            yield f"  a wrong text     {above([error_rate(rules, a, b) for a, b in others])}  of {len(others)}"
        for rate, c in rates[:worst]:
            if rate:
                yield f"    {rate:.2f}  {c.line.text} -> {c.heard} ({letters(c.line.text)} letters)"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("folder", nargs="*", type=pathlib.Path, help="the clips and records of `lhb voice`")
    ap.add_argument("--clips", type=pathlib.Path, help="lines with `file`, `lang`, `text`, and perhaps `kind`")
    ap.add_argument("--heard", type=pathlib.Path, help="the lines that the recogniser printed")
    ap.add_argument("--courses", default=".", help="a copy of language3-courses, for the rules (this folder)")
    ap.add_argument("--worst", type=int, default=5, help="how many of the worst clips to show (5)")
    a = ap.parse_args(argv)
    if bool(a.clips) != bool(a.heard) or bool(a.folder) == bool(a.clips):
        ap.error("give folders, or --clips and --heard")
    try:
        courses = Courses(find_root(a.courses))
        clips = list(from_records(courses, a.folder) if a.folder else from_lines(a.clips, a.heard))
        if unknown := {c.lang for c in clips} - set(courses.languages):
            raise ValueError(f"the courses do not have {', '.join(sorted(unknown))}")
        if not clips:
            raise ValueError("no recogniser heard a clip here")
    except (ValueError, OSError) as e:
        print(f"recogniser_rates: {e}", file=sys.stderr)
        return 1
    for line in report(courses, clips, a.worst):
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
