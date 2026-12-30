"""Write the issues of new languages for `plan.toml` from their language plans.

Each language plan is a Markdown file `<code>.md` with the table `## Levels`
and the list `## Checklist`. The script prints one issue for each language:
first the boxes of the checklist, then the books of each level for each
language of the learners. Read the text, correct it, and add it to
`plan.toml` in a pull request.
"""

import argparse
import json
import pathlib
import re

LEARNERS = "English,Vietnamese,Chinese"
LAST = (
    "Each book has sound for its dialogues and its stories",
    "A teacher or a second reader has read the book of each level",
)
SMALL = ("1 to 3", "4 to 10", "11 to 20")


def part(text, title):
    found = re.search(rf"^## {title}\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    return found[1] if found else ""


def boxes(code, text, learners):
    """All boxes of the issue of one language."""
    todo = [x[6:].strip() for x in part(text, "Checklist").splitlines() if x.startswith("- [ ]")]
    todo = [x for x in todo if x != "Units 1 to 3"]
    lines = [x for x in part(text, "Levels").splitlines() if re.match(r"\| ?[abcf]\d", x)]
    rows = [[c.strip() for c in x.split("|")[1:3]] for x in lines]
    if not todo or not rows:
        raise SystemExit(f"{code}.md has no checklist or no table of levels")
    late = [x for x in todo if x.startswith("Second read")]
    out = [x for x in todo if x not in late]  # the last box of the issue says it for all levels
    first = rows[0][0].upper()
    out += [f"{first} for {who} speakers, units {units}" for who in learners for units in SMALL]
    for level, size in rows[1:]:
        books, units = (x.strip() for x in size.split(",", 1))
        units += f" in {books} books" if books != "1" else ""
        out.append(f"The plan of the story and the words of {level.upper()}")
        out += [f"{level.upper()} for {who} speakers, {units}" for who in learners]
    return [*out, *LAST]


def issue(code, name, done):
    def q(s):
        return json.dumps(s, ensure_ascii=False)

    text = f"This is the list of the work for {name}. "
    text += "The books stay drafts until a teacher or a second reader has read them."
    head = ["[[milestones.issues]]", 'repo = "handbook"', f"title = {q(name + ', all levels')}"]
    head += [f'labels = ["kind/tracking", "kind/handbook", "lang/{code}"]', f"text = {q(text)}", "done = ["]
    return "\n".join([*head, *(f"  {q(x)}," for x in done), "]"])


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("folder", help="the folder with the language plans")
    a.add_argument("language", nargs="+", help="code and name, for example ko=Korean")
    a.add_argument("--learners", default=LEARNERS, help=f"the languages of the learners (default: {LEARNERS})")
    o = a.parse_args()
    for item in o.language:
        code, name = item.split("=", 1)
        text = (pathlib.Path(o.folder) / f"{code}.md").read_text(encoding="utf-8")
        print(issue(code, name, boxes(code, text, o.learners.split(","))), end="\n\n")


if __name__ == "__main__":
    main()
