#!/usr/bin/env python3
"""Make one sheet of all people, to look at them side by side: the body, the face in a circle, and the two moods.

usage: python sheet.py PICTURES OUT.png
"""

import io
import pathlib
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

WIDE, HIGH, HEAD, CIRCLE = 400, 350, 44, 96
MOODS = ("", "-happy", "-surprised")


def render(path, high):
    command = ["rsvg-convert", "-h", str(high), "-b", "white", str(path)]
    return Image.open(io.BytesIO(subprocess.run(command, capture_output=True, check=True).stdout)).convert("RGB")


def circle(path):
    """The face as the reader sees it. It is drawn at double size, so the edge is smooth."""
    size = CIRCLE * 2
    ring = (4, 4, size - 4, size - 4)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse(ring, fill=255)
    image = Image.new("RGB", (size, size), "white")
    image.paste(render(path, size).resize((size, size)), mask=mask)
    ImageDraw.Draw(image).ellipse(ring, outline="black", width=5)
    return image.resize((CIRCLE, CIRCLE), Image.LANCZOS)


def cell(folder, name):
    image = Image.new("RGB", (WIDE, HIGH), "white")
    body = render(folder / f"body-{name}.svg", 300)
    body.thumbnail((270, 300))
    image.paste(body, (0, 300 - body.height))
    for i, mood in enumerate(MOODS):
        image.paste(circle(folder / f"face-{name}{mood}.svg"), (290, i * (CIRCLE + 6)))
    ImageDraw.Draw(image).text((0, 308), name, fill="black", font=ImageFont.load_default(24))
    return image


def main(pictures, out):
    rows = {}
    for path in sorted(pathlib.Path(pictures).glob("*/body-*.svg")):
        rows.setdefault(path.parent, []).append(path.stem.removeprefix("body-"))
    if not rows:
        raise SystemExit(f"sheet: {pictures} has no people")
    sheet = Image.new("RGB", (WIDE * max(map(len, rows.values())) + 20, (HIGH + HEAD) * len(rows) + 10), "white")
    pen = ImageDraw.Draw(sheet)
    for j, (folder, names) in enumerate(rows.items()):
        y = j * (HIGH + HEAD) + 6
        pen.text((10, y), folder.name, fill="black", font=ImageFont.load_default(30))
        pen.line((10, y + 38, sheet.width - 10, y + 38), fill="black", width=2)
        for i, name in enumerate(names):
            sheet.paste(cell(folder, name), (10 + i * WIDE, y + 52))
    sheet.save(out)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
