"""The command line."""

import argparse
import pathlib
import sys
import time

from . import __version__
from .check import check
from .data import Courses, find_root


def run_check(args):
    start = time.monotonic()
    courses = Courses(args.root)
    unknown = [n for n in args.names if n not in courses.languages and n not in courses.pairs]
    if unknown:
        print(f"lhb: there is no language and no pair with the name {', '.join(unknown)}", file=sys.stderr)
        return 2
    problems = check(courses, args.names)
    errors = [p for p in problems if p.level == "error"]
    for p in errors if args.quiet else problems:
        print(p)
    files = sum(1 for _ in courses.all_files())
    print(f"{files} files, {len(errors)} errors, {len(problems) - len(errors)} notes, {time.monotonic() - start:.1f} s")
    return 1 if errors else 0


def parser():
    ap = argparse.ArgumentParser(prog="lhb", description="The tool of Language 3.0.")
    ap.add_argument("--version", action="version", version=f"lhb {__version__}")
    ap.add_argument("--root", type=pathlib.Path, help="the folder of the courses; the default is the nearest one")
    sub = ap.add_subparsers(dest="command", required=True)
    c = sub.add_parser("check", help="find mistakes in the course files")
    c.add_argument("names", nargs="*", help="only these languages and pairs, as `vi` or `vi-from-en`")
    c.add_argument("--quiet", action="store_true", help="print only the errors, and not the notes")
    c.set_defaults(run=run_check)
    return ap


def main(argv=None):
    args = parser().parse_args(argv)
    args.root = args.root or find_root(pathlib.Path.cwd())
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
