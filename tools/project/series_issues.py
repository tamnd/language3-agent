"""Write the issues of the vocabulary and grammar books for `plan.toml` from their plans.

Each plan is a Markdown file `<code>-<level>.md` in the folder of its series. A
title `### ` starts a group, and each row of the table below it that starts with
a number is a unit. The script prints one issue for each language and series:
for each level one box for each group of units, then the boxes that close the
level. Read the text, correct it, and add it to `plan.toml` in a pull request.
"""

import argparse
import json
import pathlib
import re

LEARNERS = {"en": "English", "vi": "Vietnamese", "zh": "Chinese"}
WHAT = {
    "vocabulary": "The course books teach words in a story. These books put the words of a level in groups.",
    "grammar": "The course books teach a form when the story needs it. These books show one small point in each unit.",
}
FORM = "Each unit has two pages: the left page shows, and on the right page the reader works."
LAST = (
    "A second person did all exercises without the key",
    "The books are in a release of the handbook and on the site",
)


def groups(text):
    """The groups of a plan: title, first unit, last unit."""
    out = []
    for line in text.splitlines():
        if line.startswith("### "):
            out.append([line[4:].strip(), []])
        elif out and (found := re.match(r"\| *(\d+) *\|", line)):
            out[-1][1].append(int(found[1]))
    return [(title, units[0], units[-1]) for title, units in out if units]


def boxes(plans, learners):
    """All boxes of the issue: `plans` has the name of each level and the text of its plan."""
    out = []
    for level, text in plans:
        found = groups(text)
        if not found:
            raise SystemExit(f"the plan of {level} has no group with units")
        out.append(f"{level}: the plan of the {found[-1][2]} units")
        out += [f"{level}, units {a} to {b}: {title}" for title, a, b in found]
        out.append(f"{level}: the two tests, the key and the index")
        out += [f"{level} for {who} speakers" for who in learners]
    return [*out, *LAST]


def plans(folder, code):
    """The level and the text of each plan of one language, in the order of the levels."""
    files = sorted(pathlib.Path(folder).glob(f"{code}-*.md"))
    return [(f.stem[len(code) + 1 :].upper().replace("-", " and "), f.read_text(encoding="utf-8")) for f in files]


def issue(code, name, series, done):
    def q(s):
        return json.dumps(s, ensure_ascii=False)

    text = f"{WHAT[series]} {FORM} This is the list of the work for {name}."
    head = ["[[milestones.issues]]", 'repo = "handbook"', f"title = {q(f'{name}, {series} books')}"]
    head += [f'labels = ["kind/tracking", "kind/handbook", "lang/{code}"]', f"text = {q(text)}", "done = ["]
    return "\n".join([*head, *(f"  {q(x)}," for x in done), "]"])


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("folder", help="the folder of one series, `vocabulary` or `grammar`")
    a.add_argument("language", nargs="+", help="code and name, for example en=English")
    o = a.parse_args()
    series = pathlib.Path(o.folder).resolve().name
    if series not in WHAT:
        raise SystemExit("the folder is `vocabulary` or `grammar`")
    for item in o.language:
        code, name = item.split("=", 1)
        learners = [who for c, who in LEARNERS.items() if c != code]
        print(issue(code, name, series, boxes(plans(o.folder, code), learners)), end="\n\n")


if __name__ == "__main__":
    main()
