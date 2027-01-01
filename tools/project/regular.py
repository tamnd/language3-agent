#!/usr/bin/env python3
"""Make a patch release of the handbook at a fixed time, when main has something new.

Each round looks at `changes/` on main. With a note it makes the next patch release, brings the new books to a folder
on this computer, starts the refresh of the site, and reports the new units in the issues of the languages. Without a
note it does nothing. Without --go it shows the steps.
"""

import argparse
import hashlib
import json
import pathlib
import sys
import tempfile
import time

import plan as p
from github import CommandError, GitHub, Shell, repository
from issues import alone
from progress import books, progress
from release import latest, release

SITE = "tamnd/language3"


def next_patch(tag):
    a, b, c = p.order(tag)
    return f"v{a}.{b}.{c + 1}"


def new_notes(shell):
    """The change notes on main that are not in a release."""
    files = shell.read("git", "ls-tree", "--name-only", "origin/main", "changes/").splitlines()
    return [f for f in files if not f.endswith("README.md")]


def place(name):
    """The place of a file of the release in the folder: PDF files at the top, EPUB files in `epub`, no others."""
    kind = pathlib.PurePath(name).suffix
    return {".pdf": pathlib.Path(name), ".epub": pathlib.Path("epub", name)}.get(kind)


def digest(path):
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def bring(shell, name, version, folder):
    """Bring the books that are new or different. It returns the names of the changed books and of the old ones.

    It removes no file: a person can keep files of their own in the folder.
    """
    assets = json.loads(shell.read("gh", "release", "view", version, "-R", name, "--json", "assets"))["assets"]
    books = {x["name"]: x for x in assets if place(x["name"])}
    changed = []
    with tempfile.TemporaryDirectory(dir=folder) as new:
        for book, asset in sorted(books.items()):
            target = folder / place(book)
            if target.is_file() and digest(target) == asset["digest"]:
                continue
            shell.read("gh", "release", "download", version, "-R", name, "-p", book, "-D", new)
            file = pathlib.Path(new, book)
            if digest(file) != asset["digest"]:
                raise CommandError(f"{book} is not the file of the release")
            target.parent.mkdir(parents=True, exist_ok=True)
            file.replace(target)
            changed.append(book)
    here = {x.name for x in [*folder.glob("*.pdf"), *folder.glob("epub/*.epub")]}
    return changed, sorted(here - books.keys())


def one_round(shell, gh, plan, milestone, folder, minutes, least):
    """One look at main. True when it made a release."""
    shell.read("git", "fetch", "-q", "--tags", "origin")
    last = latest(shell.read("git", "tag", "--list", "v*").split())
    notes = new_notes(shell)
    if last is None or len(notes) < least:
        print(f"{last}: {len(notes)} new notes, so no release")
        return False
    version = next_patch(last)
    release(shell, gh, plan, version, milestone, minutes)
    name = repository(shell.read("git", "remote", "get-url", "origin"))
    # The copy comes last, because a full disk must stop neither the site nor the issues.
    shell.do("gh", "workflow", "run", "refresh.yml", "-R", SITE)
    if not shell.go:
        print(f"would bring the books of {version} to {folder}")
        return True
    shell.read("git", "fetch", "-q", "--tags", "origin")
    with alone():
        count = progress(plan, gh, books(shell, last), books(shell, version), version)
    print(f"{count} issues of languages changed")
    try:
        changed, old = bring(shell, name, version, folder)
    except (CommandError, OSError) as e:
        print(f"regular: the books of {version} are not all in {folder}: {e}", file=sys.stderr)
        return True
    print(f"{len(changed)} new files in {folder}")
    if old:
        print(f"not in {version}: {', '.join(old)}")
    return True


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--milestone", required=True, help="the milestone that is open now, as v0.2.0")
    ap.add_argument("--dir", required=True, help="a clean worktree of the handbook that no person uses")
    ap.add_argument("--books", required=True, type=pathlib.Path, help="the folder for the PDF and EPUB files")
    ap.add_argument("--hours", type=float, help="go on, with this time between the starts of two rounds")
    ap.add_argument("--least", type=int, default=1, help="the least number of new notes for a release")
    ap.add_argument("--minutes", type=float, default=50, help="how long to wait for the merge")
    ap.add_argument("--plan", default=p.FILE)
    ap.add_argument("--go", action="store_true", help="make the releases")
    a = ap.parse_args(argv)
    if not a.books.is_dir():
        ap.error(f"{a.books} is not a folder")
    sys.stdout.reconfigure(line_buffering=True)
    while True:
        start = time.monotonic()
        print(time.strftime("%Y-%m-%d %H:%M"))
        good = True
        try:
            one_round(Shell(a.dir, a.go), GitHub(a.go), p.load(a.plan), a.milestone, a.books, a.minutes, a.least)
        except (p.PlanError, CommandError) as e:
            print(f"regular: {e}", file=sys.stderr)
            good = False
        # After a fault a person must look: the next round would stop at the same place.
        if not good or not a.hours:
            return 0 if good else 1
        time.sleep(max(0, a.hours * 3600 - (time.monotonic() - start)))


if __name__ == "__main__":
    sys.exit(main())
