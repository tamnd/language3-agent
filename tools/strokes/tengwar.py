"""Our own drawing of the letters and the vowel marks of the general use of Tengwar for Sindarin.

A letter is a list of centre lines. The baseline is y = 0, the top of a small letter is y = -400, and y goes down. The
flat edge of a broad pen goes along each line and makes its shape, see pen() in strokes.py.

All 24 main letters come from the same parts: a stem, one bow or two bows, and a bar that closes the bows. The first and
the second letter of each row have the bows on the right side, the third and the fourth on the left side. The left bow
is the right bow after half a turn.

No official source gives an order of the strokes. Our order follows the numbered arrows of the formal book hand on the
page "Tengwar Calligraphy" of Amanye Tenceli (https://at.boktypografen.se/teng_calligraphy.htm). There the small curl at
the end of a bow is a stroke of its own. We join it to the bow.
"""

import re

ANGLE = 40      # of the edge of the pen, in degrees
EDGE = 78       # the length of the edge: about a fifth of the small letters
HAIR = 11       # the thinnest line
SMALL = 0.8     # the pen for the marks
GAP = 314       # from one bow to the next
WIDTH = 332     # of a bow
ROWS = [        # (names, top of the stem, foot of the stem, number of bows)
    ("tinco parma calma quesse", -366, 246, 1),
    ("ando umbar anga ungwe", -366, 246, 2),
    ("thule formen harma hwesta", -690, -34, 1),
    ("anto ampa anca unque", -690, -34, 2),
    ("numen malta noldo nwalme", -366, -34, 2),
    ("ore vala anna vilya", -366, -34, 1),
]


def turn(path, cx, cy):
    """The same line after half a turn, and drawn from the other end."""
    v = [float(x) for x in re.findall(r"-?[\d.]+", path)]
    points = [(2 * cx - x, 2 * cy - y) for x, y in zip(v[::2], v[1::2], strict=True)][::-1]
    out = "M{:g},{:g}".format(*points[0])
    kinds = re.findall(r"[LC]", path)[::-1]
    i = 1
    for k in kinds:
        n = 3 if k == "C" else 1
        out += k + " ".join("{:g},{:g}".format(*p) for p in points[i : i + n])
        i += n
    return out


def stem(x, top, foot, flick=True):
    """A thin start from the left, the stem, and a thin end to the left. A stem below a bar has no such start."""
    start = f"M{x - 46},{top + 34}C{x - 25},{top + 17} {x - 6},{top + 6} {x},{top}" if flick else f"M{x},{top}"
    return f"{start}L{x},{foot - 16}C{x},{foot - 2} {x - 12},{foot + 6} {x - 24},{foot + 16}"


def bow(n, closed):
    """The bow n (0 or 1). It leaves the stem or the first bow as a thin line and goes over the top and down on the
    right side. An open bow ends with a small curl, a closed one on the bar."""
    x = n * GAP
    start = f"M{x + 14},-236" if n == 0 else f"M{x + 12},-262"
    a = f"{start}C{x + 64},-318 {x + 118},-368 {x + 188},-368C{x + 266},-368 {x + WIDTH},-312 {x + WIDTH},-224"
    if closed:
        return a + f"C{x + WIDTH},-146 {x + 286},-84 {x + 228},-36"
    return a + f"C{x + WIDTH},-118 {x + 250},-33 {x + 176},-33C{x + 130},-33 {x + 112},-66 {x + 126},-102"


def main_letters():
    out = {}
    for names, top, foot, bows in ROWS:
        tinco, parma, calma, quesse = names.split()
        end = (bows - 1) * GAP + WIDTH
        for name, closed in ((tinco, False), (parma, True)):
            out[name] = [stem(0, top, foot)] + [bow(i, closed) for i in range(bows)]
            if closed:
                out[name].append(f"M0,-33L{end - 40},-33C{end},-33 {end + 34},-48 {end + 62},-76")
        for name, closed in ((calma, False), (quesse, True)):
            left = [turn(bow(i, closed), 0, -200) for i in range(bows)][::-1]
            out[name] = [*left, stem(0, top, foot, not closed or top < -400)]
            if closed:
                edge = 0 if top < -400 else 14
                out[name].append(f"M{-end - 58},-326C{-end - 34},-352 {-end - 6},-367 {-end + 30},-367L{edge},-367")
    return out


CROSS = [       # romen: a short line to the lower right, then the long line from the upper right to the tail
    "M-152,-318C-128,-350 -106,-368 -84,-368C-34,-368 -4,-256 44,-86",
    "M52,-330C82,-358 112,-370 142,-366C188,-360 206,-326 196,-274C174,-168 -66,-6 -78,126C-86,200 -26,232 58,170",
]
WAVE = "M-214,-318C-184,-350 -152,-367 -112,-367L140,-367C178,-367 208,-380 238,-404"
LETTERS = main_letters() | {
    "romen": CROSS,
    "arda": [*CROSS, "M-62,-214C-118,-190 -160,-150 -168,-112C-174,-70 -140,-54 -108,-84"],
    "lambe": [
        WAVE,
        "M-10,-367C-110,-322 -194,-212 -194,-88C-194,52 -104,134 18,134"
        "C138,134 224,48 224,-64C224,-122 194,-146 160,-126",
    ],
    "alda": [
        WAVE,
        "M-10,-367C-110,-334 -178,-280 -178,-206C-178,-138 -132,-114 -60,-114L66,-114C146,-114 194,-90 194,-30"
        "C194,70 90,136 -18,136C-90,136 -126,94 -86,48",
    ],
    "silme": [
        "M170,-604C60,-520 -132,-400 -132,-216C-132,-102 -66,-33 22,-33"
        "C108,-33 168,-90 168,-166C168,-238 106,-266 62,-222",
    ],
    "esse": [
        "M120,-596C20,-520 -90,-444 -90,-336C-90,-256 -36,-214 24,-214C62,-214 92,-228 120,-260",
        "M10,-208C-84,-186 -140,-112 -140,-22C-140,80 -72,138 14,138C98,138 150,84 150,18C150,-42 98,-66 62,-28",
    ],
    "hyarmen": [
        "M-160,-600C-130,-644 -96,-668 -66,-656C2,-630 66,-250 114,-104C134,-42 164,-20 210,-66",
        "M44,-330C-6,-190 -70,-52 -116,-36C-148,-26 -174,-50 -166,-88",
    ],
    "hwesta-sindarinwa": [
        "M0,-344C-28,-360 -58,-367 -90,-367C-204,-367 -288,-290 -288,-184"
        "C-288,-92 -224,-33 -136,-33C-84,-33 -40,-60 -6,-98",
        "M-46,-656C-25,-673 -6,-684 0,-690L0,-33L96,-33C134,-33 160,-46 186,-74",
    ],
    "yanta": [
        "M-104,-306C-84,-338 -62,-366 -38,-366C4,-366 32,-190 78,-84C98,-36 126,-20 168,-62",
        "M42,-232C0,-146 -54,-60 -96,-40C-126,-28 -146,-48 -140,-80",
    ],
    "ure": [
        "M10,-367C-88,-367 -148,-294 -148,-194C-148,-100 -92,-33 -4,-33",
        "M10,-367C94,-367 150,-300 150,-204C150,-104 94,-33 -4,-33",
    ],
    "telco": [stem(0, -366, -34)],
    "ara": [stem(0, -366, 246)],
}
LETTERS["silme-nuquerna"] = [turn(LETTERS["silme"][0], 0, -198)]
LETTERS["esse-nuquerna"] = [turn(x, 0, -118) for x in LETTERS["esse"]][::-1]

# Where a mark stands when it is not over the middle of the letter: over the bows at the side of a tall stem.
OVER = {"thule": 170, "formen": 170, "harma": -170, "hwesta": -170, "hwesta-sindarinwa": -170}
OVER |= {"anto": 320, "ampa": 320, "anca": -320, "unque": -320}


def dot(x, y):
    return f"M{x - 13},{y - 16}L{x + 13},{y + 16}"


# The marks: 0, 0 is the middle of the lowest line of the mark.
MARKS = {
    "a": [dot(-60, -34), dot(60, -34), dot(0, -126)],
    "e": ["M-30,-8C-6,-46 24,-98 40,-140"],
    "i": [dot(0, -48)],
    "o": ["M-44,-6C-40,-86 -4,-150 40,-150C82,-150 80,-106 46,-94"],
    "u": ["M-34,-104C-40,-146 -4,-160 30,-150C82,-134 66,-46 -46,-8"],
    "y": [dot(-62, -36), dot(62, -36)],
    "nasal": ["M-118,-22C-92,-50 -64,-60 -30,-52C10,-42 50,-22 118,-70"],
    "double": ["M-118,94C-92,66 -64,56 -30,64C10,74 50,94 118,46"],
    "inside": ["M-70,-196L74,-196"],
}
