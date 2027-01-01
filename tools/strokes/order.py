"""Compare the order of the strokes with a second source.

Japanese: KanjiVG has a line for each stroke. A pair of strokes has another order when the lines fit better after an
exchange, and a stroke has another direction when its line fits better from the other end.

Chinese: Conway Stroke Data has the kinds of the strokes in their order, as 3251135: 1 a line to the right, 2 a line
down, 3 a stroke to the lower left, 4 a dot or a stroke to the lower right, 5 a stroke with a bend. kinds() says which
kinds a line can be. So this test does not see it when two strokes of the same kind change places.
"""

import itertools
import math
import re

from shapely import LineString


def curve(d):
    """The points of a path of KanjiVG."""
    tokens = re.findall(r"[MmCcSsLl]|-?\d*\.?\d+", d)
    out, here, turn, command, i = [], (0, 0), (0, 0), "", 0
    while i < len(tokens):
        if tokens[i].isalpha():
            command, i = tokens[i], i + 1
        size = {"M": 1, "L": 1, "S": 2, "C": 3}[command.upper()]
        x, y = here if command.islower() else (0, 0)
        v = [float(t) for t in tokens[i : i + 2 * size]]
        p = [(x + a, y + b) for a, b in zip(v[::2], v[1::2], strict=True)]
        i += 2 * size
        if size == 1:
            out.append(p[0])
            turn = p[0]
        else:
            a = p[0] if size == 3 else (2 * here[0] - turn[0], 2 * here[1] - turn[1])
            for t in (k / 12 for k in range(1, 13)):
                w = ((1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t * t, t**3)
                out.append(tuple(sum(m * q[k] for m, q in zip(w, (here, a, *p[-2:]), strict=True)) for k in (0, 1)))
            turn = p[-2]
        here = p[-1]
    return out


def fit(lines):
    """13 points of each line, in a square of the size 1 around the sign."""
    x, y = zip(*(p for line in lines for p in line), strict=True)
    size = max(max(x) - min(x), max(y) - min(y)) or 1
    out = []
    for line in lines:
        line = LineString([((a - min(x)) / size, (b - min(y)) / size) for a, b in line])
        out.append([line.interpolate(i / 12, normalized=True).coords[0] for i in range(13)])
    return out


def far(a, b):
    return sum(math.dist(p, q) for p, q in zip(a, b, strict=True)) / len(a)


def differences(ours, others):
    """What is not the same in two lists of lines, as text."""
    a, b = fit(ours), fit(others)
    n = range(len(a))
    out = [f"direction of {i + 1}" for i in n if far(a[i], b[i]) > far(a[i][::-1], b[i])]
    for i, j in itertools.combinations(n, 2):
        if far(a[i], b[i]) + far(a[j], b[j]) > far(a[i], b[j]) + far(a[j], b[i]) + 0.01:
            out.append(f"order of {i + 1} and {j + 1}")
    return out


def angle(a, b):
    return math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))


def kinds(line):
    """The kinds that a stroke can be. The numbers are angles: 0 to the right, 90 down, 180 to the left."""
    line = LineString(line)
    n = 20
    p = [line.interpolate(i / n, normalized=True).coords[0] for i in range(n + 1)]
    p = p[2:] if line.length > 200 else p       # a brush can start with a small hook
    parts = [angle(a, b) for a, b in zip(p, p[4:], strict=False)]
    ways = angle(p[0], p[int(len(p) * 0.78)]), angle(*line.coords[:: len(line.coords) - 1])  # without the hook
    turn = max(abs((a - b + 180) % 360 - 180) for a in parts for b in parts)
    more = 14 if line.length < 330 else 0       # a short stroke can have more angles
    limits = {"1": (-85, 28), "2": (66, 118), "3": (93, 185), "4": (8, 118 if line.length < 330 else 88)}
    out = {k for k, (low, high) in limits.items() if any(low - more <= w <= high + more for w in ways)}
    return out | ({"5"} if turn >= 45 else set())


def sequences(text):
    """All sequences of an entry of Conway Stroke Data: 3121(534|543) is 3121534 or 3121543."""
    groups = re.findall(r"\(.*?\)", text)
    text = re.sub(r"\\(\d)", lambda m: groups[int(m[1]) - 1], text)      # 朋 is (3511|3544)\1: the same group again
    parts = [p.split("|") for p in re.split(r"[()]", text)]
    return ["".join(p) for p in itertools.product(*parts)]


def conway(data):
    """{sign: its sequences}"""
    found = re.findall(r"^U\+\w+!?\t(.)[\^*]?\t(\S+)$", data, re.M)
    return {sign: sequences(text) for sign, text in found}


def same(lines, wanted):
    """The lines can be one of the sequences."""
    ours = [kinds(line) for line in lines]
    return any(len(w) == len(ours) and all(c in k for c, k in zip(w, ours, strict=True)) for w in wanted)
