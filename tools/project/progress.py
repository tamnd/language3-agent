#!/usr/bin/env python3
"""Compare two releases of the handbook and bring the issues of the languages to the state of the new one.

An issue "<Language>, all levels" gets a tick for each box that is now true, and one comment that lists the new units.
The tool reads only the names of the files in the two releases. Without --go it shows what it would send.
"""

import argparse
import collections
import re
import sys

import plan as p
from github import CommandError, GitHub, Shell
from issues import Remote, alone

UNIT = re.compile(r"books/(\w+)/(\w+)/([a-z]\d)(?:-(\d))?/(\d+)\.(?:md|txt)")
STORY = re.compile(r"books/(\w+)/story-([a-z]\d)\.md")
TITLE = ", all levels"
LEARNERS = {"en": "English", "vi": "Vietnamese", "zh": "Chinese"}
BOOK = re.compile(r"([A-Z]\d) for (\w+) speakers"
                  r"(?:, (?:units (\d+) to (\d+)|(\d+) (?:units|workshops)(?: in \d books)?))?")
PLAN = re.compile(r"The plan of the story and the words of ([A-Z]\d)")


class Books:
    """The units of one release: {(language, level, learner): {(book, unit), ...}} and the plans of the stories."""

    def __init__(self, names):
        self.units = collections.defaultdict(set)
        self.plans = set()
        for name in names:
            if m := UNIT.fullmatch(name):
                self.units[m[1], m[3].upper(), LEARNERS.get(m[2], m[2])].add((int(m[4] or 1), int(m[5])))
            elif m := STORY.fullmatch(name):
                self.plans.add((m[1], m[2].upper()))

    def true(self, language, line):
        """Is this line of the checklist true? Lines about other things than units and plans are for a person."""
        if m := PLAN.fullmatch(line):
            return (language, m[1]) in self.plans
        m = BOOK.fullmatch(line)
        if not m:
            return False
        level, learner, first, last, number = m.groups()
        units = self.units.get((language, level, learner), set())
        if first:
            return {(1, n) for n in range(int(first), int(last) + 1)} <= units
        if number:
            return len(units) >= int(number)
        # No number in the line: the book is complete when it has all units of the longest version.
        longest = max((len(u) for (a, b, _), u in self.units.items() if (a, b) == (language, level)), default=0)
        return bool(units) and len(units) == longest


def spans(numbers):
    """The numbers in short form, as `1 to 6 and 9`."""
    out = []
    for n in sorted(numbers):
        if out and out[-1][1] == n - 1:
            out[-1][1] = n
        else:
            out.append([n, n])
    return " and ".join(f"{a}" if a == b else f"{a} to {b}" for a, b in out)


def news(language, old, new):
    """One line for each book with new units."""
    for (lang, level, learner), units in sorted(new.units.items()):
        fresh = units - old.units.get((lang, level, learner), set())
        if lang != language or not fresh:
            continue
        several = level in ("B1", "B2", "C1") or any(book > 1 for book, _ in units)
        for book in sorted({b for b, _ in fresh}):
            numbers = {n for b, n in fresh if b == book}
            word = "unit" if len(numbers) == 1 else "units"
            yield f"{level} for {learner} speakers{f', book {book}' if several else ''}: {word} {spans(numbers)}"


def comment(version, lines, ticked):
    parts = []
    if lines:
        parts.append("\n".join([f"Handbook {version} has new units:", "", *(f"- {x}" for x in lines)]))
    if ticked:
        parts.append("\n".join(["Now complete in the checklist:", "", *(f"- {x}" for x in ticked)]))
    return "\n\n".join(parts)


def tick_lines(body, lines):
    """Tick exactly these lines. The function `tick` of the plan looks only at the first words."""
    def one(m):
        return f"- [x] {m[2]}" if m[2].strip() in lines else m[0]
    return p.BOX.sub(one, body)


def progress(plan, gh, old, new, version):
    """Bring all issues of the languages to the state of the release. It returns the number of changed issues."""
    remote, count = Remote(plan, gh), 0
    for issue in (i for m in plan.milestones for i in m.issues if i.title.endswith(TITLE)):
        language = next((x.removeprefix("lang/") for x in issue.labels if x.startswith("lang/")), None)
        lines = list(news(language, old, new))
        row = remote.need(issue.repo, remote.issues(issue.repo).get(issue.title), f"the issue \"{issue.title}\"")
        body = row["body"] or ""
        ticked = [line for on, line in p.boxes(body) if not on and new.true(language, line)]
        if not lines and not ticked:
            continue
        count += 1
        path = f"repos/{plan.path(issue.repo)}/issues/{row['number']}"
        if ticked:
            gh.send("PATCH", path, body=tick_lines(body, ticked))
        gh.send("POST", f"{path}/comments", body=comment(version, lines, ticked))
    return count


def books(shell, tag):
    return Books(shell.read("git", "ls-tree", "-r", "--name-only", tag, "books/").splitlines())


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("old", help="the tag of the release before, as v0.1.14")
    ap.add_argument("new", help="the tag of the new release")
    ap.add_argument("--dir", required=True, help="a folder with the handbook and both tags")
    ap.add_argument("--plan", default=p.FILE)
    ap.add_argument("--go", action="store_true", help="change GitHub")
    a = ap.parse_args(argv)
    shell = Shell(a.dir, a.go)
    try:
        with alone():
            count = progress(p.load(a.plan), GitHub(a.go), books(shell, a.old), books(shell, a.new), a.new)
    except (p.PlanError, CommandError) as e:
        print(f"progress: {e}", file=sys.stderr)
        return 1
    print(f"{count} issues {'changed' if a.go else 'to change'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
