#!/usr/bin/env python3
"""Make one book of the handbook as it is now in a worktree, and look at its pages.

`book` checks the lessons, makes the PDF and the EPUB on the host, fetches them, and puts the pages on one sheet.
`pair` puts two pages of a PDF side by side. The README says how to choose the host.
"""

import argparse
import math
import pathlib
import re
import shlex
import subprocess
import sys
import tempfile

from host import MADE, Host

NAME = re.compile(r"[A-Za-z0-9][\w.-]*")
FAULTS = 3      # the status of the script on the host when the book is made and a check found faults


def book_name(folder):
    """The name in book.yaml: the name of the files too."""
    found = re.search(r"^name:[ \t]*(\S+)[ \t]*$", (folder / "book.yaml").read_text(encoding="utf-8"), re.M)
    if not found or not NAME.fullmatch(found[1]):
        raise ValueError(f"{folder}/book.yaml has no correct line `name:`")
    return found[1]


def pages(text):
    """`4-9` or `4` as the first and the last page."""
    found = re.fullmatch(r"(\d+)(?:-(\d+))?", text)
    if not found or not 1 <= int(found[1]) <= int(found[2] or found[1]):
        raise argparse.ArgumentTypeError(f"{text} is not a page as 4 or pages as 4-9")
    return int(found[1]), int(found[2] or found[1])


def number(text):
    if not text.isdecimal() or not int(text):
        raise argparse.ArgumentTypeError(f"{text} is not a number from 1")
    return int(text)


def script(book, name, span=None, dpi=60, epub=True, last=None):
    """What the host does. The fonts are the same for each preview, so they have one folder."""
    q, press = shlex.quote, "uv run -q --locked python -m press"
    pdf = q(f"dist/{name}.pdf")
    lines = ["mkdir -p build ../fonts", "rm -rf dist png build/fonts", "mkdir png", "ln -s ../../fonts build/fonts",
             "uv run -q --locked python scripts/fonts.py ../fonts", "faults=0",
             f"{press}.check {q(book)} || faults={FAULTS}"]
    if book.startswith("books/"):       # a worktree from before the levels does not have these two checks
        lines += [f"if [ -f press/{x}.py ]; then {press}.{x} {q(book)} || faults={FAULTS}; fi"
                  for x in ("levels", "method")]
    lines += [f"{press} {q(book)} --out dist{'' if epub else ' --no-epub'}",
              f"count=$(pdfinfo {pdf} | sed -n 's/^Pages: *//p')"]
    if epub:
        lines += [f"echo {q(f'dist/{name}.epub')} >build/made.txt", f"bash scripts/epubcheck.sh || faults={FAULTS}"]
    chosen = ""
    if span:
        chosen = f"-f {span[0]} -l {span[1]} "
    elif last:
        chosen = f"-f $((count > {last} ? count - {last} + 1 : 1)) "
    lines += [f"pdftoppm -r {dpi} {chosen}-png {pdf} png/p", 'echo "$count pages"', "exit $faults"]
    return "\n".join(lines)


def send(host, folder, tree, book, press=None, pictures=None):
    """The files for one book. With `press` the design comes from another worktree, and from this one all books of the
    same language, as books/vi: the checks compare the versions for different learners."""
    lessons = "/".join(book.split("/")[:2])
    if press:
        host.send(press, folder, exclude=[*MADE, "/png", f"/{lessons}"])
        host.run(folder, f"mkdir -p {shlex.quote(lessons)}")
        host.send(tree / lessons, f"{folder}/{lessons}")
        if (tree / "pictures").is_dir():
            host.send(tree / "pictures", f"{folder}/pictures", delete=False)
    else:
        host.send(tree, folder, exclude=[*MADE, "/png"])
    if pictures:
        host.send(pictures, f"{folder}/pictures", delete=False)


def sheet(folder, columns):
    """All pages of the folder on one picture."""
    count = len(list(folder.glob("p-*.png")))
    out = folder.parent / "sheet.png"
    tile = f"{min(columns, count)}x{math.ceil(count / columns)}"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-pattern_type", "glob", "-i", f"{folder}/p-*.png",
                    "-vf", f"tile={tile}:padding=10:color=gray", "-frames:v", "1", str(out)], check=True)
    return out


def make(host, a):
    tree, book = a.worktree.resolve(), pathlib.PurePosixPath(a.book).as_posix()
    name = book_name(tree / book)
    label = a.name or name
    if not NAME.fullmatch(label) or label in ("fonts", "places"):
        raise ValueError(f"{label} cannot be the name of a folder")
    lessons = sorted(str(p.relative_to(tree)) for p in (tree / book).glob("*.md"))
    if subprocess.run([sys.executable, "scripts/style.py", *lessons], cwd=tree).returncode:
        raise ValueError("correct the style first")
    folder = f"preview/{label}"
    host.run(folder, "true")
    send(host, folder, tree, book, a.press and a.press.resolve(), a.pictures)
    status = host.run(folder, script(book, name, a.pages, a.dpi, a.epub, a.last), heavy=True)
    if status not in (0, FAULTS):
        raise ValueError("the book was not made")
    out = a.out or pathlib.Path(tempfile.gettempdir()) / "language3-preview" / label
    host.fetch(f"{folder}/dist", out)
    host.fetch(f"{folder}/png", out / "pages", delete=True)
    print(sheet(out / "pages", a.columns))
    print(out / f"{name}.pdf")
    if status:
        print("preview: the checks above found faults", file=sys.stderr)
    return 1 if status else 0


def pair(a):
    out = a.out or a.pdf.with_name(f"{a.pdf.stem}-{a.first}-{a.second}.png")
    with tempfile.TemporaryDirectory() as folder:
        for side, page in (("left", a.first), ("right", a.second)):
            subprocess.run(["pdftoppm", "-r", str(a.dpi), "-f", str(page), "-l", str(page), "-singlefile", "-png",
                            str(a.pdf), f"{folder}/{side}"], check=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", f"{folder}/left.png", "-i", f"{folder}/right.png",
                        "-filter_complex", "hstack", str(out)], check=True)
    print(out)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="command", required=True)
    b = sub.add_parser("book", help="make one book and look at its pages")
    b.add_argument("worktree", type=pathlib.Path, help="a worktree of language3-handbook")
    b.add_argument("book", help="the folder of the book in it, as books/vi/en/a1")
    some = b.add_mutually_exclusive_group()
    some.add_argument("--pages", type=pages, help="only these pages as pictures, as 4-9 (all)")
    some.add_argument("--last", type=number, metavar="N", help="only the last N pages as pictures")
    b.add_argument("--dpi", type=int, default=60, help="the size of the pictures: 60 for a sheet, 110 to read (60)")
    b.add_argument("--columns", type=int, default=6, help="how many pages stand side by side on the sheet (6)")
    b.add_argument("--press", type=pathlib.Path, help="take the design from this other worktree of the handbook")
    b.add_argument("--pictures", type=pathlib.Path, help="add the pictures of this folder")
    b.add_argument("--name", help="the name of the preview, when you make the same book in two ways")
    b.add_argument("--no-epub", dest="epub", action="store_false", help="make only the PDF, which is faster")
    b.add_argument("--out", type=pathlib.Path, help="where the files go (the folder language3-preview for "
                                                    "temporary files)")
    p = sub.add_parser("pair", help="put two pages side by side")
    p.add_argument("pdf", type=pathlib.Path)
    p.add_argument("first", type=int)
    p.add_argument("second", type=int)
    p.add_argument("--dpi", type=int, default=95)
    p.add_argument("--out", type=pathlib.Path, help="the PNG file (beside the PDF)")
    a = ap.parse_args(argv)
    try:
        return pair(a) if a.command == "pair" else make(Host.from_environment(), a)
    except (OSError, ValueError, subprocess.CalledProcessError) as e:
        print(f"preview: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
