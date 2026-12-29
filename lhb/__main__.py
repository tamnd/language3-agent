"""The command line."""

import argparse
import datetime
import json
import pathlib
import sys
import time

import yaml

from . import __version__, new
from .check import check
from .data import Courses, find_root
from .grammar import GrammarError
from .join import JoinError, join, pairs
from .pack import PackError, pack
from .reader import ReaderError, Sheet, html, report, sign, take
from .voice import CHECKS, NOT_RUN, VoiceError, lines, speaker, voice_unit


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


def run_pack(args):
    courses = Courses(args.root)
    try:
        for folder in (args.audio, args.strokes):
            if folder and not folder.is_dir():
                raise PackError(f"the folder {folder} does not exist")
        if args.strokes and not any(args.strokes.glob("*/source.json")):
            raise PackError(f"the folder {args.strokes} has no strokes: give the folder `strokes` of language3-data")
        found, codes = {}, args.codes or pairs(courses)
        if not codes:
            raise PackError("there is no pair here yet")
        names = sorted({n for code in codes for n in (code, *code.split("-from-"))})
        errors = [p for p in check(courses, names) if p.level == "error"]
        if errors:
            raise PackError(f"the data has {len(errors)} errors: run `lhb check` first")
        for code in codes:
            found[code] = pack(courses, code, args.audio, args.preview, args.strokes)
        args.out.mkdir(parents=True, exist_ok=True)
        for code, (files, units) in found.items():
            for name, data in files.items():
                (args.out / name).write_bytes(data)
            sounds = sum(name.endswith(".zip") for name in files)
            more = ", with strokes" if any("-strokes." in name for name in files) else ""
            print(f"{code}: {len(units)} units, {sounds} of them with audio{more}, "
                  f"{sum(map(len, files.values()))} bytes")
    except (PackError, JoinError, GrammarError, OSError) as e:
        print(f"lhb: {e}", file=sys.stderr)
        return 2
    return 0


def run_reader(args):
    try:
        found = take(args.take) if args.take else None
        code, unit, source = ((found[k] for k in ("language", "unit", "from")) if found
                              else (args.code, args.unit, args.source))
        if not (code and unit and (found or args.out)):
            raise ReaderError("write `lhb reader vi a1-u01 --out page.html`, or `lhb reader --take answers.json`")
        courses = Courses(args.root)
        names = [code, f"{code}-from-{source}"] if source else [code]
        errors = [p for p in check(courses, names) if p.level == "error"]
        if errors:
            raise ReaderError(f"the data has {len(errors)} errors: run `lhb check {' '.join(names)}` first")
        sheet = Sheet(courses, code, unit, source)
        if found:
            lines, reasons = report(sheet, found)
            print("\n".join(lines))
            if not args.sign:
                return 0
            if reasons:
                raise ReaderError("this is not signed: " + ", and ".join(reasons))
            sign(sheet, found)
            print(f"{sheet.file.where}: the state is now `read`")
            return 0
        args.out.write_text(html(sheet), encoding="utf-8")
    except (ReaderError, GrammarError, OSError) as e:
        print(f"lhb: {e}", file=sys.stderr)
        return 2
    empty = f", {sheet.missing} texts are empty" if sheet.missing else ""
    print(f"{args.out}: {len(sheet.items)} lines to read{empty}")
    return 0


def run_voice(args):
    try:
        courses = Courses(args.root)
        language = courses.languages.get(args.code)
        if not language or args.unit not in language["units"]:
            raise VoiceError(f"there is no unit {args.unit} in the language {args.code}")
        errors = [p for p in check(courses, [args.code]) if p.level == "error"]
        if errors:
            raise VoiceError(f"the data has {len(errors)} errors: run `lhb check {args.code}` first")
        if not args.voice:
            if args.out or args.engine or args.recogniser:
                raise VoiceError("--out, --engine and --recogniser need --voice")
            for line in lines(courses, args.code, args.unit):
                print(f"{line.id}\t{line.text}")
            return 0
        if not args.out:
            raise VoiceError("--voice needs --out: the folder with the audio of all languages")
        found = voice_unit(courses, args.code, args.unit, speaker(args.voice, courses, args.code), args.out,
                           args.engine, args.recogniser)
    except (VoiceError, PackError, OSError) as e:
        print(f"lhb: {e}", file=sys.stderr)
        return 2
    print("\n".join([*(f"a person accepts: {x}" for x in found.notes), *found.faults,
                     f"{found.clips} clips, {found.made} of them new, {len(found.faults)} faults"]))
    for name in CHECKS:
        if left := sum(r[name] == NOT_RUN for r in found.results):
            print(f"the check `{name}` did not run for {left} clips")
    return 1 if found.faults else 0


def run_book(args):
    from . import book, epub, pdf
    courses = Courses(args.root)
    errors = [p for p in check(courses) if p.level == "error"] if args.pair else []
    if errors:
        print(f"lhb: the data has {len(errors)} errors: run `lhb check` first", file=sys.stderr)
        return 1
    try:
        b = book.make(courses, args.pair, args.text, args.labels, args.edition, args.date or "")
        data, cover = pdf.render(b, args.fonts)
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / f"{b.name}.pdf").write_bytes(data)
        epub.write(b, args.out / f"{b.name}.epub", cover)
    except (book.BookError, JoinError) as e:
        print(f"lhb: {e}", file=sys.stderr)
        return 2
    except ModuleNotFoundError as e:
        print(f"lhb: the books need `{e.name}`: install `lhb[book]`", file=sys.stderr)
        return 2
    print(f"{b.name}: {len(b.chapters)} chapters, {b.missing} texts missing, state {b.state}")
    return 0


def run_export(args):
    from . import anki, export
    from .book import BookError
    try:
        if not (args.anki or args.csv):
            raise export.ExportError("write --anki, --csv or both")
        if args.audio and not args.audio.is_dir():
            raise export.ExportError(f"the folder {args.audio} does not exist")
        courses, found = Courses(args.root), {}
        names = sorted({args.pair, *args.pair.split("-from-")})
        errors = [p for p in check(courses, names) if p.level == "error"]
        if errors:
            raise export.ExportError(f"the data has {len(errors)} errors: run `lhb check` first")
        e = export.Export(courses, args.pair, args.audio, args.labels)
        clips, notes = sum(len(x.clips) for x in e.items), None
        if args.anki:
            date = args.date and datetime.datetime.fromisoformat(f"{args.date}T00:00:00+00:00")
            found["apkg"], notes = anki.package(e, int(date.timestamp()) if date else export.changed(args.root))
        if args.csv:
            found["csv"] = export.table(e)
        args.out.mkdir(parents=True, exist_ok=True)
        for end, data in found.items():
            (args.out / f"{args.pair}.{end}").write_bytes(data)
    except (export.ExportError, BookError, PackError, JoinError, GrammarError, OSError) as e:
        print(f"lhb: {e}", file=sys.stderr)
        return 2
    left = f", {len(e.items) - notes} with no meaning are not in the deck" if notes not in (None, len(e.items)) else ""
    print(f"{args.pair}: {len(e.items)} words and sentences{left}, {clips} clips, state {e.state}")
    return 0


def day(text):
    return datetime.date.fromisoformat(text).isoformat()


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
    k = sub.add_parser("pack", help="make the files that the app downloads: course, audio, strokes and index")
    k.add_argument("codes", nargs="*", help="the pairs, as `ko-from-en`. No pair means all pairs")
    k.add_argument("--out", type=pathlib.Path, required=True, metavar="FOLDER", help="write the files into this folder")
    k.add_argument("--audio", type=pathlib.Path, metavar="FOLDER",
                   help="the clips, with one folder for each language and unit, as `ko/a1-u01`")
    k.add_argument("--strokes", type=pathlib.Path, metavar="FOLDER",
                   help="the folder `strokes` of language3-data. Only the languages in it get a file with strokes")
    k.add_argument("--preview", action="store_true",
                   help="also take the units that no reader has read. The files say that they are a preview")
    k.set_defaults(run=run_pack)
    r = sub.add_parser("reader", help="make the page for a reader of a unit, or read the answers that come back")
    r.add_argument("code", nargs="?", help="the code of the language, as `vi`")
    r.add_argument("unit", nargs="?", help="the unit, as `a1-u01`")
    r.add_argument("--from", dest="source", metavar="CODE",
                   help="the reader reads the texts for learners who speak this language, and not the unit itself")
    r.add_argument("--out", type=pathlib.Path, metavar="FILE", help="the page: one HTML file, no network needed")
    r.add_argument("--take", type=pathlib.Path, metavar="FILE", help="show the answers from this file of a reader")
    r.add_argument("--sign", action="store_true",
                   help="with --take: when the reader agrees with all lines, set the state of the unit to `read`")
    r.set_defaults(run=run_reader)
    v = sub.add_parser("voice", help="list the clips of a unit, make them with an engine, and check them")
    v.add_argument("code", help="the code of the language, as `vi`")
    v.add_argument("unit", help="the unit, as `a1-u01`")
    v.add_argument("--voice", type=pathlib.Path, metavar="FILE",
                   help="the description of the voice. Without it, the command only lists the clips")
    v.add_argument("--out", type=pathlib.Path, metavar="FOLDER",
                   help="the clips, with one folder for each language and unit, as `vi/a1-u01`")
    v.add_argument("--engine", metavar="COMMAND",
                   help="the program that makes the clips. Without it, the command checks the clips that are there")
    v.add_argument("--recogniser", metavar="COMMAND", help="the program that writes what it hears in each clip")
    v.set_defaults(run=run_voice)
    b = sub.add_parser("book", help="make a book as EPUB and PDF, for a pair, from chapters in Markdown, or from both")
    b.add_argument("pair", nargs="?", help="the pair, as `ko-from-en`")
    b.add_argument("--text", type=pathlib.Path, help="a folder with book.yaml and chapters, as 01-start.md")
    b.add_argument("--labels", type=pathlib.Path, help="the words of the book itself, in the language of the learner")
    b.add_argument("--out", type=pathlib.Path, required=True, help="the folder for the two files")
    b.add_argument("--edition", default="", help="the number of the edition, as `0.1.0`")
    b.add_argument("--date", type=day, help="the date of the edition, as `2027-01-31`")
    b.add_argument("--fonts", type=pathlib.Path, help="the folder in which the fonts are kept")
    b.set_defaults(run=run_book)
    e = sub.add_parser("export", help="make a deck for Anki, a table as CSV, or both, from the course of a pair")
    e.add_argument("pair", help="the pair, as `ko-from-en`")
    e.add_argument("--anki", action="store_true", help="write the deck, as `ko-from-en.apkg`")
    e.add_argument("--csv", action="store_true", help="write the table, as `ko-from-en.csv`")
    e.add_argument("--out", type=pathlib.Path, default=pathlib.Path("."), metavar="FOLDER",
                   help="write the files into this folder; the default is the folder in which you are")
    e.add_argument("--audio", type=pathlib.Path, metavar="FOLDER",
                   help="the clips, with one folder for each language and unit, as `ko/a1-u01`")
    e.add_argument("--labels", type=pathlib.Path, metavar="FILE",
                   help="the words of the deck itself, in the language of the learner, as for `lhb book`")
    e.add_argument("--date", type=day, help="the date of the deck, as `2027-01-31`. Anki updates a note only when the "
                   "new deck has a later date. The default is the time of the last commit in the courses")
    e.set_defaults(run=run_export)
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
