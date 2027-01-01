#!/usr/bin/env python3
# /// script
# requires-python = ">=3.12"
# dependencies = ["shapely==2.1.2"]
# ///
"""Make the stroke data of a set of signs: for each sign the strokes in the order of the hand.

Each stroke has a shape, a centre line and a place for its number. README.md describes the form and the sources.

usage: uv run tools/strokes/strokes.py LESSONS [LESSONS ...] --out FOLDER [--cache build/strokes]

LESSONS is a folder with the lessons of a course book, for example books of language3-handbook. The script takes the
signs from the blocks "words", "signs" and "strokes". It downloads each source at a fixed version and checks its sha256.
"""

import argparse
import gzip
import hashlib
import json
import math
import pathlib
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET

from shapely import LineString, Point, Polygon, affinity, unary_union
from shapely.geometry.polygon import orient

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import devanagari  # noqa: E402
import hangul  # noqa: E402
import order  # noqa: E402
import tengwar  # noqa: E402

RAW = "https://raw.githubusercontent.com/"
HANZI = RAW + "skishore/makemeahanzi/00a40192cc20ebf7d44fcd2978fba3a72cee798a/"
CJK = RAW + "parsimonhi/animCJK/5bcfadee2ecdea8f87bea22fef6985017b116191/"
CONWAY = RAW + "stroke-input/stroke-input-data/9cc6aab87b41a7ffe81734520f2ae01a0fc898dc/"
KANJIVG = "https://github.com/KanjiVG/kanjivg/releases/download/r20260714/kanjivg-20260714.xml.gz"
SOURCES = {     # name: (address, sha256)
    "hanzi": (HANZI + "graphics.txt", "a28c478b5178e98f67f510b2d52fde08a69dc664654ef43498253b9b764d46ee"),
    "simplified": (CJK + "graphicsZhHans.txt", "bb8fb4e896b3148fd90d459febb8e86b0973925667e96de0d914b47989853656"),
    "kanji": (CJK + "graphicsJa.txt", "60d53220b3b09935c912a8cf1b7d3ba256af0803b7b0abb3b1bb1ba5f1c3e795"),
    "kana": (CJK + "graphicsJaKana.txt", "75bebed86fe1e69198406738927c79f2c39655c8f3a4e533559ed358add5a7eb"),
    "kanjivg": (KANJIVG, "d4a8e5e11533fe6a5d81a158b2c153964322641d2982c90a919461f3c06dca6b"),
    "kinds": (
        CONWAY + "codepoint-character-sequence.txt",
        "1304919cad309c7c75be5b6aa9dfa343b588665d183b1270c9bf8b273812b2f0",
    ),
}
KANA = "\u3041-\u3096\u309b-\u309e\u30a1-\u30fa\u30fc-\u30fe"
SIGN = re.compile(rf"[{KANA}\u3005\u3400-\u9fff]")
BLOCK = re.compile(r"^::: (signs|strokes|words)\b[^\n]*\n(.*?)^:::$", re.S | re.M)
# Japanese signs where AnimCJK has another order than KanjiVG: the middle of the lower part of 糸 comes first.
MIDDLE_FIRST = "約絵緒紙紅純級細紹終組経結絡給統絶続綿緑線練縦納縁締"
# Chinese signs where Conway Stroke Data has another order. The numbers on the pages of zdic.net agree with ours:
# 125211 and 41525135112534354. For 再 the picture 再-bw.png on Wikimedia Commons does so too.
AGREED = {"再", "赢"}
# Chinese signs where Make Me a Hanzi has another order. AnimCJK and Conway Stroke Data agree: 盖 starts as 美.
EXCHANGE = {"盖": (4, 5)}
# The same stroke is a dot in one source and a short line in the other. For 筆 and 笑 it is the last one of the bamboo,
# and for 線 and 縁 the last one of the thread.
STYLE = {"曜": ["direction of 13"], **{x: ["direction of 6"] for x in "笑筆等筋答算符筒箸範築簿籍籠線縁"}}
BOX = 1000      # each sign stands in a square of 1000 units, and y goes down
FRAME = Polygon([(28, 28), (972, 28), (972, 972), (28, 972)])


# Lines and shapes


def even(line, step=10):
    """The points of a line, all at the same distance."""
    n = max(2, round(line.length / step))
    return [line.interpolate(i / n, normalized=True).coords[0] for i in range(n + 1)]


def points(d, step=10):
    """The points of an SVG path of lines and curves (M, L, Q and C, with large letters only)."""
    out = []
    for k, rest in re.findall(r"([MLQC])([^MLQCZ]*)", d):
        v = [float(n) for n in re.findall(r"-?[\d.]+", rest)]
        size = {"M": 1, "L": 1, "Q": 2, "C": 3}[k]
        p = list(zip(v[::2], v[1::2], strict=True))
        for i in range(0, len(p), size):
            curve = [out[-1], *p[i : i + size]] if size > 1 else [p[i]]
            for j in range(1, 25) if size > 1 else (1,):
                here = curve
                while len(here) > 1:
                    t = j / 24
                    here = [(a + (c - a) * t, b + (e - b) * t) for (a, b), (c, e) in zip(here, here[1:], strict=False)]
                out.append(here[0])
    return even(LineString(out), step)


def smooth(line):
    """A soft curve through a few points (Catmull-Rom). The sources give only a few points for a line."""
    p = [a for a, b in zip(line, [None, *line], strict=False) if a != b]
    if len(p) < 3:
        return p
    p = [(2 * p[0][0] - p[1][0], 2 * p[0][1] - p[1][1]), *p, (2 * p[-1][0] - p[-2][0], 2 * p[-1][1] - p[-2][1])]
    out = [p[1]]
    for a, b, c, d in zip(p, p[1:], p[2:], p[3:], strict=False):
        at = [0]
        for x, y in ((a, b), (b, c), (c, d)):
            at.append(at[-1] + math.dist(x, y) ** 0.5)

        def mix(x, y, s, e, t):
            k = (t - s) / (e - s)
            return (x[0] + (y[0] - x[0]) * k, x[1] + (y[1] - x[1]) * k)

        for i in range(1, 9):
            t = at[1] + (at[2] - at[1]) * i / 8
            ab, bc, cd = mix(a, b, at[0], at[1], t), mix(b, c, at[1], at[2], t), mix(c, d, at[2], at[3], t)
            out.append(mix(mix(ab, bc, at[0], at[2], t), mix(bc, cd, at[1], at[3], t), at[1], at[2], t))
    return out


def path(shape, tolerance=0.7):
    """A shape as an SVG path."""
    shape = shape.simplify(tolerance)
    out = []
    for p in shape.geoms if hasattr(shape, "geoms") else [shape]:
        p = orient(p)
        for ring in (p.exterior, *p.interiors):
            c = [(round(x), round(y)) for x, y in ring.coords[:-1]]
            c = [a for a, b in zip(c, c[-1:] + c[:-1], strict=True) if a != b]
            out.append("M" + "L".join(f"{x} {y}" for x, y in c) + "Z")
    return "".join(out)


def pen(line, scale=1.0):
    """The area that the flat edge of a broad pen covers along the line. The edge keeps its angle, so a line to the
    lower right is thick and a line to the upper right is thin."""
    a = math.radians(tengwar.ANGLE)
    x, y = math.cos(a) * tengwar.EDGE / 2 * scale, -math.sin(a) * tengwar.EDGE / 2 * scale
    nib = LineString([(-x, -y), (x, y)]).buffer(tengwar.HAIR / 2, quad_segs=4)
    places = [affinity.translate(nib, *p) for p in line]
    return unary_union([a.union(b).convex_hull for a, b in zip(places, places[1:], strict=False)])


def brush(line, thin_end=False, width=84):
    """The area of a soft brush: a little wider at the start, and thin at the end if the stroke has a thin end."""
    line = LineString(line)
    out = []
    for i in range(n := max(8, round(line.length / 8))):
        at = i / (n - 1) * line.length
        size = 0.86 + 0.2 * math.exp(-at / 45)
        if thin_end:
            size *= 1 - 0.72 * (at / line.length) ** 2.2
        else:
            size += 0.12 * math.exp(-(line.length - at) / 40)
        out.append(line.interpolate(at).buffer(width / 2 * size, quad_segs=6))
    return unary_union([a.union(b).convex_hull for a, b in zip(out, out[1:], strict=False)])


def number(line, whole, taken, box):
    """A place for the number near to the start of the stroke, with free space around it."""
    x, y = line.coords[0]
    ahead = line.interpolate(min(80, line.length / 2))
    back = math.atan2(y - ahead.y, x - ahead.x)
    best = None
    for far in (62, 74, 88, 106):
        for i in range(24):
            a = back + i * math.pi / 12
            p = Point(x + far * math.cos(a), y + far * math.sin(a))
            free = min(p.distance(whole), 52)
            others = min([p.distance(q) for q in taken] + [96])
            outside = 0 if box.contains(p) else 60
            score = free * 1.6 + others + 9 * math.cos(a - back) - (far - 62) * 0.35 - outside
            if best is None or score > best[0]:
                best = (score, p)
    return best[1]


def finish(strokes, box=FRAME):
    """[(line, area, path of the area)] to the data of a sign."""
    whole, out, taken = unary_union([area for _, area, _ in strokes]), [], []
    for line, _, shape in strokes:
        line = LineString(line)
        taken.append(number(line, whole, taken, box))
        thin = [[round(x), round(y)] for x, y in line.simplify(1.2).coords]
        out.append({"shape": shape, "line": thin, "number": [round(taken[-1].x), round(taken[-1].y)]})
    return out


# The sources


def fetch(name, cache):
    url, digest = SOURCES[name]
    file = cache / url.rsplit("/", 1)[1]
    if not file.exists():
        cache.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "curl/8"}), timeout=300) as r:
            file.write_bytes(r.read())
    data = file.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise SystemExit(f"strokes: {url} has a wrong sha256")
    return data


def rows(name, signs, cache):
    """The rows of the signs in a file of Make Me a Hanzi or of AnimCJK: a JSON object in each line."""
    for row in fetch(name, cache).decode().splitlines():
        r = json.loads(row)
        if r["character"] in signs:
            yield r["character"], pieces(r["strokes"], r["medians"])


def pieces(shapes, lines):
    """[(the pieces of a stroke, its line)]. AnimCJK cuts a stroke that crosses itself into pieces, as in the kana の.
    Each piece has a line of the full length, and only the start is different. So two lines with the same end are one
    stroke, and the line of the first piece is the true one."""
    out = []
    for shape, line in zip(shapes, lines, strict=True):
        if out and len(line) > 4 and out[-1][1][-4:] == line[-4:]:
            out[-1][0].append(shape)
        else:
            out.append(([shape], line))
    return out


def outlines(strokes):
    """The strokes of a row in our square. In the source the square has 1024 units, and y goes up from -124 to 900."""
    k = BOX / 1024

    def place(m):
        return f"{round(float(m[1]) * k)} {round((900 - float(m[2])) * k)}"

    out = []
    for shapes, line in strokes:
        shapes = [re.sub(r"(-?[\d.]+)[ ,]+(-?[\d.]+)", place, d) for d in shapes]
        shapes = [re.sub(r"\s*([MLQCZ])\s*", r"\1", d) for d in shapes]
        area = unary_union([Polygon(points(d, 6)).buffer(0) for d in shapes])
        out.append((smooth([(x * k, (900 - y) * k) for x, y in line]), area, "".join(shapes)))
    return finish(out)


def kanjivg(signs, cache):
    """The lines of the strokes of each sign in KanjiVG."""
    all_signs = ET.fromstring(gzip.decompress(fetch("kanjivg", cache)))
    named = {chr(int(x.get("id").rpartition("_")[2], 16)): x for x in all_signs}
    return {x: [order.curve(p.get("d")) for p in named[x].iter("path")] for x in signs if x in named}


def signs_of(target, signs, cache):
    """The data of the signs. A second source must have the same number of strokes for each sign, and the same order."""
    if target == "zh":
        found = dict(rows("hanzi", signs, cache))
        second = {x: len(s) for x, s in rows("simplified", signs, cache)}
        for x, (i, j) in EXCHANGE.items():
            if x in found:
                found[x][i], found[x][j] = found[x][j], found[x][i]
    else:
        found = dict(rows("kana", signs, cache)) | dict(rows("kanji", signs, cache))
        lines = kanjivg(signs, cache)
        second = {x: len(s) for x, s in lines.items()}
        for x in MIDDLE_FIRST:
            if x in found:
                found[x][3], found[x][4] = found[x][4], found[x][3]
    if missing := sorted(signs - found.keys()):
        raise SystemExit(f"strokes: no data for {' '.join(missing)}")
    if other := [f"{x} ({len(found[x])} and {second.get(x)})" for x in sorted(found) if second.get(x) != len(found[x])]:
        raise SystemExit(f"strokes: the two sources do not have the same number of strokes: {', '.join(other)}")
    out = {x: outlines(found[x]) for x in sorted(found)}
    ours = {x: [s["line"] for s in v] for x, v in out.items()}
    if target == "zh":
        known = order.conway(fetch("kinds", cache).decode())
        other = [x for x in ours if x not in AGREED and not order.same(ours[x], known.get(x, []))]
    else:
        found = {x: order.differences(ours[x], lines[x]) for x in ours}
        other = [f"{x} ({', '.join(d)})" for x, d in found.items() if d != STYLE.get(x, [])]
    if other:
        raise SystemExit(f"strokes: the second source has another order of the strokes: {', '.join(other)}")
    return out


def jamo():
    """The letters of Hangul."""
    out = {}
    for name, lines in sorted(hangul.LETTERS.items()):
        lines = [(points(d.rstrip(">")), d.endswith(">")) for d in lines]
        areas = [brush(p, thin, 76 if name in "ㄲㄸㅃㅆㅉ" else 84) for p, thin in lines]
        out[name] = finish([(p, a, path(a)) for (p, _), a in zip(lines, areas, strict=True)])
    return out


def aksharas():
    """The letters of Hindi: the strokes of each letter. A vowel sign has also a pale letter on which it stands."""

    def draw(lines):
        lines = [points(d) for d in lines]
        areas = [brush(p, False, 80) for p in lines]
        return finish([(p, a, path(a)) for p, a in zip(lines, areas, strict=True)])

    out = {name: draw(lines) for name, lines in sorted(devanagari.LETTERS.items())}
    for name, (base, lines) in sorted(devanagari.SIGNS.items()):
        out[name] = {"under": [{"shape": s["shape"]} for s in draw(base)], "strokes": draw(lines)}
    return out


def letters():
    """Our tengwar. The numbers of a letter are in its own units: the baseline is y = 0."""
    big = Polygon([(-900, -950), (900, -950), (900, 420), (-900, 420)])

    def draw(lines, scale=1.0, step=10):
        lines = [points(d, step) for d in lines]
        areas = [pen(p, scale) for p in lines]
        return [(p, a, path(a)) for p, a in zip(lines, areas, strict=True)]

    out = {"letters": {}, "marks": {}}
    for name, lines in tengwar.LETTERS.items():
        strokes = draw(lines)
        x0, y0, x1, y1 = unary_union([a for _, a, _ in strokes]).bounds
        size = {"left": round(x0), "right": round(x1), "top": round(y0), "foot": round(y1)}
        out["letters"][name] = size | {"over": tengwar.OVER.get(name), "strokes": finish(strokes, big)}
    for name, lines in tengwar.MARKS.items():
        out["marks"][name] = finish(draw(lines, tengwar.SMALL, 3), big)
    return out


# The books


def wanted(folder):
    """The signs that the lessons below a folder teach: {"zh": signs, "ja": signs}. The path gives the language that a
    book teaches, as in books/ja/en/01.md or books/ja/en/a1/01.md."""
    out = {"zh": set(), "ja": set()}
    for file in sorted(folder.resolve().rglob("[0-9][0-9].md")):
        if "books" not in file.parts or (target := file.parts[file.parts.index("books") + 1]) not in out:
            continue
        for kind, body in BLOCK.findall(file.read_text(encoding="utf-8")):
            for line in body.splitlines():
                if kind == "strokes" and line.startswith("hand: "):      # the book sets it in a font
                    continue
                parts = re.sub(r"^\w+: ", "", line).split(" | ")
                more = parts[-1].partition("=")[0] if kind == "signs" else ""      # an example: 名字 = name
                out[target] |= set(SIGN.findall(parts[0] + more))
    return out


def save(file, data):
    """One sign in each line, so that a change is easy to see."""

    def text(x, **more):
        return json.dumps(x, ensure_ascii=False, **more)

    lines = [f"{text(k)}: {text(v, separators=(',', ':'))}" for k, v in data.items()]
    file.write_text("{\n" + ",\n".join(lines) + "\n}\n", encoding="utf-8")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("lessons", nargs="*", type=pathlib.Path)
    p.add_argument("--out", type=pathlib.Path, required=True)
    p.add_argument("--cache", type=pathlib.Path, default=pathlib.Path("build/strokes"))
    a = p.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    signs = {"zh": set(), "ja": set()}
    for folder in a.lessons:
        for target, found in wanted(folder).items():
            signs[target] |= found
    if signs["ja"]:     # a learner needs all kana, also when no lesson shows one of them
        signs["ja"] |= {chr(c) for c in range(0x3041, 0x30FF) if re.match(f"[{KANA}]", chr(c))}
    for target, found in signs.items():
        if found:
            save(a.out / f"{target}.json", signs_of(target, found, a.cache))
            print(f"{target}: {len(found)} signs")
    save(a.out / "hi.json", aksharas())
    save(a.out / "ko.json", jamo())
    save(a.out / "tengwar.json", letters())


if __name__ == "__main__":
    main()
