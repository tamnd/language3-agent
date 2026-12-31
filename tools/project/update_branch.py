"""Bring the newest main into the branch of a folder, and solve the conflicts that have a clear answer.

A squash merge makes one new commit on main. A branch that started from the
merged branch then has conflicts with its own old text. The script keeps the
file of the branch when the file of main is in the history of the branch. It
also removes the change notes that are already in a release, and it takes the
table of the books in the README from main: a release writes that table. It never guesses: when a conflict is left,
it names the file, makes no commit and ends with the status 1.
"""

import argparse
import pathlib
import re
import subprocess
import sys

MAIN = "origin/main"
# The rows of a table that has links to the files of the latest release.
TABLE = re.compile(r"(?:^\|.*\n)*^\|.*/releases/latest/download/.*\n(?:^\|.*\n)*", re.M)


def git(folder, *args, ok=(0,)):
    done = subprocess.run(("git", "-C", folder, *args), capture_output=True, text=True, encoding="utf-8")
    if done.returncode not in ok:
        raise SystemExit(f"git {' '.join(args[:3])} failed\n{done.stdout[-600:]}{done.stderr[-900:]}".rstrip())
    return done.stdout.strip()


def book_links(folder):
    """Let the script of the handbook write the table of the books. True when the README changed."""
    script = pathlib.Path(folder) / "scripts" / "books_table.py"
    if not script.is_file():
        return False
    done = subprocess.run((sys.executable, str(script)), capture_output=True, text=True, encoding="utf-8")
    if done.returncode:
        raise SystemExit(f"{script} failed\n{done.stdout[-600:]}{done.stderr[-900:]}".rstrip())
    return bool(git(folder, "diff", "--name-only", "--", "README.md"))


def main_table(folder, main=MAIN):
    """Put the table of the books of main into the README. True when the README changed."""
    file = pathlib.Path(folder) / "README.md"
    if not file.is_file() or not git(folder, "rev-parse", "--verify", "-q", f"{main}:README.md", ok=(0, 1)):
        return False
    old, found = file.read_text(encoding="utf-8"), TABLE.search(git(folder, "show", f"{main}:README.md") + "\n")
    new = TABLE.sub(lambda _: found[0], old, count=1) if found else old
    file.write_text(new, encoding="utf-8")
    return new != old


def conflicts(folder):
    return git(folder, "diff", "--name-only", "--diff-filter=U").splitlines()


def in_history(folder, path, main=MAIN):
    """Did the branch have the file of main at some time?"""
    blob = git(folder, "rev-parse", "--verify", "-q", f"{main}:{path}", ok=(0, 1))
    if not blob:
        return False
    commits = git(folder, "log", "--format=%H", "HEAD", "--", path).splitlines()
    return any(git(folder, "rev-parse", "--verify", "-q", f"{c}:{path}", ok=(0, 1)) == blob for c in commits)


def released_notes(folder, main=MAIN):
    """Change notes of the branch that main had and removed at a release."""
    here = git(folder, "ls-files", "changes").splitlines()
    there = set(git(folder, "ls-tree", "--name-only", main, "changes/").splitlines())
    return [n for n in sorted(set(here) - there) if git(folder, "log", "-1", "--format=%H", main, "--", n)]


def update(folder, fetch=True, main=MAIN):
    """Merge main. Return the files that a person must look at."""
    if git(folder, "status", "--porcelain", "--untracked-files=no"):
        raise SystemExit(f"{folder} has changes without a commit. Commit them first.")
    if fetch:
        git(folder, "fetch", "-q", "origin")
    git(folder, "merge", "--no-commit", "--no-ff", main, ok=(0, 1))
    for path in conflicts(folder):
        if path == "README.md" or path.startswith("changes/"):
            continue
        if in_history(folder, path, main):
            git(folder, "checkout", "--ours", "--", path)
            git(folder, "add", "--", path)
            print(f"kept the file of the branch: {path}")
    if "README.md" in conflicts(folder):
        git(folder, "checkout", "--theirs", "--", "README.md")
        git(folder, "add", "--", "README.md")
        print("took the README of main")
    if main_table(folder, main):
        git(folder, "add", "--", "README.md")
        print("took the table of the books from main")
    for note in released_notes(folder, main):
        git(folder, "rm", "-q", "-f", "--", note)
        print(f"removed a note that is in a release: {note}")
    left = conflicts(folder)
    if left:
        return left
    if git(folder, "rev-parse", "-q", "--verify", "MERGE_HEAD", ok=(0, 1)):
        git(folder, "commit", "-q", "--no-edit")
    elif git(folder, "diff", "--cached", "--name-only"):
        git(folder, "commit", "-q", "-m", "Bring the branch in line with main")
    return left


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("folder", nargs="+", help="the folder of a branch")
    a.add_argument("--no-fetch", action="store_true", help="use the main that is already here")
    o = a.parse_args()
    bad = False
    for folder in o.folder:
        print(f"== {folder}")
        left = update(folder, not o.no_fetch)
        for path in left:
            print(f"look at the conflict in {path}")
        bad = bad or bool(left)
        if not left:
            print((git(folder, "diff", "--stat", MAIN).splitlines() or ["no difference from main"])[-1].strip())
    sys.exit(bad)


if __name__ == "__main__":
    main()
