#!/usr/bin/env python3
"""Write the text of the pull request for one unit: what the unit has, and what nobody has checked yet.

The numbers come from the course data, so run it with the packages of lhb: `uv run python tools/project/unit_text.py`.
"""

import argparse
import sys

from lhb.check import check
from lhb.data import Courses, find_root
from lhb.join import join

READ = ("read", "heard", "tried")       # the states after a person has read a text


def names(items):
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"


def text(courses, code, unit, extra=(), unsure=()):
    """The text, or a ValueError with the first thing that is not ready."""
    if code not in courses.languages or unit not in courses.languages[code]["units"]:
        raise ValueError(f"languages/{code}/units/{unit}.yaml does not exist")
    errors = [x for x in check(courses, [code]) if x.level == "error"]
    if errors:
        raise ValueError(f"`lhb check {code}` finds {len(errors)} errors. The first one: {errors[0]}")
    english = {c: part["files"]["language"].data["name"]["en"] for c, part in courses.languages.items()}
    expert = courses.languages[code]["files"]["language"].data.get("read_by") == "expert"
    sources = [s for s in courses.sources() if s != code]
    if not sources:
        raise ValueError("no language has the folder `texts`, so nobody can learn the unit")
    joined = {s: join(courses, f"{code}-from-{s}", [unit]) for s in sources}
    u = joined[sources[0]]["units"][0]
    counts = [f"{len(u[k])} {k if len(u[k]) != 1 else k[:-1]}" for k in ("words", "patterns", "sentences", "questions")]
    parts = [f"a {k}" for k in ("scene", "story", "task") if u.get(k)]
    about = f" It is about: {u['can_do']}" if u["can_do"] else ""
    lines = ["## Changes", "",
             f"- The unit `{unit}` of {english[code]} has {names(counts + parts)}.{about}",
             *(f"- {x}" for x in extra), "", "## Checks", "", f"- `lhb check {code}` finds no errors."]
    for s in sources:
        missing = len(joined[s]["missing"])
        lines.append(f"- `lhb join {code}-from-{s}` makes the unit for {english[s]} speakers, and "
                     + (f"the number of missing texts is {missing}." if missing else "no text is missing."))
    unit_data = courses.languages[code]["units"][unit].data
    lines += ["", "## Not checked", "", *(f"- {x}" for x in unsure)]
    if unit_data["state"] not in READ:
        reader = "expert" if expert else "native speaker"
        lines.append(f"- No {reader} of {english[code]} and no teacher has read the unit.")
    for s in sources:
        topic = courses.languages[s]["topics"].get(unit_data.get("topic"))
        if topic and topic.data.get("state") not in READ:
            lines.append(f"- No native speaker of {english[s]} has read the texts for the learners.")
    if lines[-1] == "":
        lines.append("- Nothing that we know of.")
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("language", help="the code of the language, as ko")
    ap.add_argument("unit", help="as a1-u04")
    ap.add_argument("--courses", default=".", help="a copy of language3-courses (this folder)")
    ap.add_argument("--change", action="append", default=[], help="one more line for the part Changes")
    ap.add_argument("--unsure", action="append", default=[], help="one line about a text that you are not sure of")
    a = ap.parse_args(argv)
    try:
        print(text(Courses(find_root(a.courses)), a.language, a.unit, a.change, a.unsure), end="")
    except ValueError as e:
        print(f"unit_text: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
