"""Our own drawing of the letters of Hangul: 19 consonants and 21 vowels.

A letter is a list of centre lines in a square of 1000 units, and y goes down. brush() in strokes.py makes the shape of
each line. A line with ">" at the end becomes thin there, as the left leg of ㅅ.

The order of the strokes and their directions follow two Korean pages for people who teach children to write:
https://geulssibang.com/hangul/order/ and https://sandpia.com/my-ganada/ko/stroke-order. The two pages agree on the 14
basic consonants and the 10 basic vowels. The first page also has the rule for the double consonants and the vowels of
two parts: first the left or the upper part, each in its own order. The guide of the National Institute of Korean
Language gives only the general rule: left before right, top before bottom.
"""

import re


def h(x, y, to):
    """A line to the right. A hand lets it rise a little."""
    return f"M{x},{y + 6}L{to},{y - 6}"


def v(x, y, to):
    """A line down."""
    return f"M{x},{y}L{x},{to}"


def place(lines, x, y, wide, high):
    """The same lines, smaller and at another place."""
    return [
        re.sub(
            r"(-?[\d.]+),(-?[\d.]+)",
            lambda m: f"{x + float(m[1]) * wide:g},{y + float(m[2]) * high:g}",
            d,
        )
        for d in lines
    ]


RING = (
    "M{0},{1}C{2},{1} {3},{4} {3},{5}C{3},{6} {2},{7} {0},{7}C{8},{7} {9},{6} {9},{5}C{9},{4} {8},{1} {0},{1}"
)


def ring(x, y, wide, high):
    """A circle from the top, against the clock."""
    a, b = wide * 0.55, high * 0.55
    numbers = (x, y - high, x - a, x - wide, y - b, y, y + b, y + high, x + a, x + wide)
    return RING.format(*(round(n) for n in numbers))


LEG = "M500,215C486,420 384,640 210,775>"
FOOT = "M462,452C540,590 640,700 795,765"
BENT = "L{0},{1}C628,480 440,660 212,785>"

LETTERS = {
    "ㄱ": ["M235,262L742,250C742,480 706,650 640,800"],
    "ㄴ": ["M262,205L262,735L795,722"],
    "ㄷ": [h(245, 245, 765), "M255,275L255,750L795,738"],
    "ㄹ": ["M240,222L752,212L752,478", h(250, 492, 735), "M255,520L255,785L795,772"],
    "ㅁ": [v(265, 235, 775), "M285,245L745,235L745,775", h(285, 755, 730)],
    "ㅂ": [v(265, 205, 785), v(740, 205, 785), h(285, 480, 722), h(285, 765, 722)],
    "ㅅ": [LEG, FOOT],
    "ㅇ": [ring(500, 500, 285, 285)],
    "ㅈ": ["M225,262" + BENT.format(760, 250), "M478,520C560,640 660,730 800,785"],
    "ㅊ": [h(400, 150, 610), "M225,322" + BENT.format(760, 310), "M478,560C560,670 660,750 800,800"],
    "ㅋ": ["M235,262L742,250C742,480 706,650 640,800", h(245, 515, 700)],
    "ㅌ": [h(245, 225, 765), h(255, 485, 740), "M255,250L255,775L795,762"],
    "ㅍ": [h(210, 245, 790), v(380, 285, 720), v(620, 285, 720), h(190, 750, 810)],
    "ㅎ": [h(400, 160, 610), h(205, 320, 795), ring(500, 640, 215, 190)],
    "ㅏ": [v(430, 130, 870), h(465, 485, 730)],
    "ㅑ": [v(430, 130, 870), h(465, 385, 730), h(465, 600, 730)],
    "ㅓ": [h(270, 485, 535), v(580, 130, 870)],
    "ㅕ": [h(270, 385, 535), h(270, 600, 535), v(580, 130, 870)],
    "ㅗ": [v(500, 300, 600), h(130, 645, 870)],
    "ㅛ": [v(375, 300, 600), v(625, 300, 600), h(130, 645, 870)],
    "ㅜ": [h(130, 375, 870), v(500, 412, 790)],
    "ㅠ": [h(130, 375, 870), v(375, 412, 790), v(625, 412, 790)],
    "ㅡ": [h(130, 500, 870)],
    "ㅣ": [v(500, 130, 870)],
    "ㅐ": [v(330, 160, 840), h(365, 485, 610), v(655, 130, 870)],
    "ㅒ": [v(330, 160, 840), h(365, 385, 610), h(365, 600, 610), v(655, 130, 870)],
    "ㅔ": [h(215, 485, 425), v(470, 160, 840), v(685, 130, 870)],
    "ㅖ": [h(215, 385, 425), h(215, 600, 425), v(470, 160, 840), v(685, 130, 870)],
}
SHORT = {      # the upper part of a vowel of two parts, at the left
    "ㅗ": [v(345, 420, 645), h(130, 690, 570)],
    "ㅜ": [h(130, 470, 570), v(350, 507, 800)],
    "ㅡ": [h(130, 660, 570)],
}
TALL = {
    "ㅏ": [v(690, 130, 870), h(725, 485, 890)],
    "ㅐ": [v(660, 160, 840), h(695, 485, 805), v(850, 130, 870)],
    "ㅓ": [h(610, 620, 725), v(770, 130, 870)],
    "ㅔ": [h(610, 620, 690), v(735, 160, 840), v(880, 130, 870)],
    "ㅣ": [v(740, 130, 870)],
}
for name, upper, side in (
    ("ㅘ", "ㅗ", "ㅏ"),
    ("ㅙ", "ㅗ", "ㅐ"),
    ("ㅚ", "ㅗ", "ㅣ"),
    ("ㅝ", "ㅜ", "ㅓ"),
    ("ㅞ", "ㅜ", "ㅔ"),
    ("ㅟ", "ㅜ", "ㅣ"),
    ("ㅢ", "ㅡ", "ㅣ"),
):
    LETTERS[name] = [*SHORT[upper], *TALL[side]]
for name, one in zip("ㄲㄸㅃㅆㅉ", "ㄱㄷㅂㅅㅈ", strict=True):
    LETTERS[name] = [*place(LETTERS[one], -25, 60, 0.56, 0.88), *place(LETTERS[one], 455, 60, 0.56, 0.88)]
