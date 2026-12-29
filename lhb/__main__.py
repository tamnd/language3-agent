"""The command line."""

import argparse
import json
import pathlib
import sys
import time

import yaml

from . import __version__, new
from .check import check
from .data import Courses, find_root
from .join import JoinError, join, pairs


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


def run_new(args):
    try:
        if args.what == "language":
            log = new.language(args.root, args.code, args.name, args.english, args.iso, args.script)
        elif args.what == "texts":
            log = new.texts(args.root, args.code)
        elif args.what == "topic":
            log = new.topic(args.root, args.code)
        else:
            log = new.unit(args.root, args.code, args.unit)
    except new.NewError as e:
        print(f"lhb: {e}", file=sys.stderr)
        return 2
    except yaml.YAMLError as e:
        print("lhb: a file is not correct YAML. Run `lhb check` to see which one.", file=sys.stderr)
        print(f"  {' '.join(str(e).split())}", file=sys.stderr)
        return 2
    print("\n".join(log) or "Nothing is missing.")
    if args.what != "topic":
        print("\n".join(new.status(args.root, [args.code])))
    return 0


def run_status(args):
    print("\n".join(new.status(args.root, args.names)) or "There are no languages here. Run `lhb new language`.")
    return 0


def run_join(args):
    courses = Courses(args.root)
    errors = [p for p in check(courses) if p.level == "error"]
    if errors:
        print(f"lhb: the data has {len(errors)} errors: run `lhb check` first", file=sys.stderr)
        return 1
    missing = 0
    try:
        for code in args.pairs or pairs(courses):
            course = join(courses, code)
            missing += len(course["missing"])
            text = json.dumps(course, ensure_ascii=False, separators=(",", ":"))
            if args.out:
                args.out.mkdir(parents=True, exist_ok=True)
                (args.out / f"{code}.json").write_text(text + "\n", encoding="utf-8")
                print(f"{code}: {len(course['units'])} units, {len(course['missing'])} texts missing, "
                      f"state {course['state']}")
            else:
                print(text)
    except JoinError as e:
        print(f"lhb: {e}", file=sys.stderr)
        return 2
    return 1 if missing and args.complete else 0


def parser():
    ap = argparse.ArgumentParser(prog="lhb", description="The tool of Language 3.0.")
    ap.add_argument("--version", action="version", version=f"lhb {__version__}")
    ap.add_argument("--root", type=pathlib.Path, help="the folder of the courses; the default is the nearest one")
    sub = ap.add_subparsers(dest="command", required=True)
    c = sub.add_parser("check", help="find mistakes in the course files")
    c.add_argument("names", nargs="*", help="only these languages and pairs, as `vi` or `vi-from-en`")
    c.add_argument("--quiet", action="store_true", help="print only the errors, and not the notes")
    c.set_defaults(run=run_check)
    n = sub.add_parser("new", help="make the files of a new language, a new unit, a new topic or new texts")
    n.set_defaults(run=run_new)
    what = n.add_subparsers(dest="what", required=True)
    x = what.add_parser("language", help="lhb new language ko --name 한국어 --english Korean --iso kor --script Kore")
    x.add_argument("code", help="the code of the language, as `ko`")
    x.add_argument("--name", default="", help="the name in the language itself")
    x.add_argument("--english", default="", help="the name in English")
    x.add_argument("--iso", default="", help="the code of three letters from ISO 639-3")
    x.add_argument("--script", default="Latn", help="the code of the script from ISO 15924; the default is Latn")
    x = what.add_parser("texts", help="lhb new texts ko: the texts for learners who speak this language")
    x.add_argument("code", help="the code of the language, as `ko`")
    x = what.add_parser("topic", help="lhb new topic order-food")
    x.add_argument("code", metavar="name", help="the name of the topic, as `order-food`")
    x = what.add_parser("unit", help="lhb new unit ko a1-u01")
    x.add_argument("code", help="the code of the language, as `ko`")
    x.add_argument("unit", help="the unit, as `a1-u01`")
    j = sub.add_parser("join", help="make the courses: join each language with the texts of each group of learners")
    j.add_argument("pairs", nargs="*", help="only these pairs, as `vi-from-en`; the default is all pairs")
    j.add_argument("--out", type=pathlib.Path, help="write one JSON file for each pair into this folder")
    j.add_argument("--complete", action="store_true", help="end with an error when a text is missing")
    j.set_defaults(run=run_join)
    s = sub.add_parser("status", help="show what is there, what is missing and the next step")
    s.add_argument("names", nargs="*", help="only these languages")
    s.set_defaults(run=run_status)
    return ap


def main(argv=None):
    args = parser().parse_args(argv)
    args.root = args.root or find_root(pathlib.Path.cwd())
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
