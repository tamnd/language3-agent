#!/usr/bin/env python3
"""Count the words of the lessons of the handbook, and name each part that is longer than its limit.

The limits are in briefs/lean.md. The folder of a lesson says who learns: books/<target>/<learner>/<level>/NN.md.
"""

import argparse
import dataclasses
import pathlib
import re
import sys

# The most words of a part: of the whole unit, and of each block of this kind.
UNIT, PROSE, PARAGRAPH = 1100, 150, 25
BLOCKS = {"first": 25, "culture": 60, "task": 35, "next": 15}
RECALL, WHY, INSTRUCTION = 10, 10, 10
# A written word of Vietnamese is one syllable, so the same text has more words.
MORE = {"vi": 1.3}
SIGNS_IN_A_WORD = {"zh": 1.5}

WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)*")
HAN = re.compile(r"[\u3400-\u9fff\U00020000-\U0003ffff]")


LEVEL = re.compile(r"[a-cf][12](?:-\d+)?")


@dataclasses.dataclass
class Part:
    kind: str           # the name of the block, or `prose` for the text outside of the blocks
    line: int
    lines: list         # (number of the line, text)


def words(text, learner="en"):
    """How many words a text has. A sign with its reading above it, as {日本|にほん}, is one word."""
    text = re.sub(r"\{[^|}]*\|[^}]*\}", "x", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    if learner in SIGNS_IN_A_WORD:
        signs = len(HAN.findall(text))
        return len(WORD.findall(HAN.sub(" ", text))) + round(signs / SIGNS_IN_A_WORD[learner])
    return len(WORD.findall(text))


def learner_of(path):
    """The language of the learner from the folders. A book has a folder for its level, as `a1`; a chapter has none."""
    folder = path.resolve().parent
    return (folder.parent if LEVEL.fullmatch(folder.name) else folder).name


def parts(text):
    """The parts of a lesson, without its head and the headings."""
    lines = list(enumerate(text.splitlines(), 1))
    if lines and lines[0][1] == "---":
        end = next((i for i, x in lines[1:] if x == "---"), 0)
        lines = lines[end:]
    out, block = [], None
    prose = Part("prose", 1, [])
    for i, line in lines:
        if line.startswith("::: "):
            block = Part(line.split()[1], i, [])
            out.append(block)
        elif line.strip() == ":::":
            block = None
        elif line.strip() and not line.startswith("#"):
            (block or prose).lines.append((i, line))
    return [prose, *out]


def check(text, learner="en"):
    """The number of words of the unit, its limit, and (line, message) for each part that is too long."""
    more, found = MORE.get(learner, 1), []

    def limit(line, name, count, most):
        most = round(most * more)
        if count > most:
            found.append((line, f"{name} has {count} words, and the limit is {most}"))

    total = 0
    for part in parts(text):
        counts = [(i, x, words(x, learner)) for i, x in part.lines]
        count = sum(n for *_, n in counts)
        if part.kind != "sources":
            total += count
        if part.kind == "prose":
            limit(part.line, "the text outside of the blocks", count, PROSE)
            for i, _, n in counts:
                limit(i, "the paragraph", n, PARAGRAPH)
        elif part.kind in BLOCKS:
            limit(part.line, f"`{part.kind}`", count, BLOCKS[part.kind])
        elif part.kind == "recall":
            for i, x, _ in counts:
                limit(i, "the question", words(x.split(" | ")[0], learner), RECALL)
        elif part.kind == "mistake":
            for i, x, _ in counts:
                if x.startswith("why:"):
                    limit(i, "the reason", words(x[4:], learner), WHY)
        elif part.kind == "exercise" and counts and not re.match(r"\d+\. |= |bank:|listen:", counts[0][1]):
            limit(counts[0][0], "the instruction", counts[0][2], INSTRUCTION)
    limit(1, "the unit", total, UNIT)
    return total, round(UNIT * more), sorted(found)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("files", nargs="+", type=pathlib.Path, metavar="FILE")
    ap.add_argument("--learner", help="the language of the learner (from the folder)")
    a = ap.parse_args(argv)
    status = 0
    for path in a.files:
        total, most, found = check(path.read_text(encoding="utf-8"), a.learner or learner_of(path))
        print(f"{path}: {total} of {most} words")
        for line, message in found:
            print(f"{path}:{line}: {message}")
            status = 1
    return status


if __name__ == "__main__":
    sys.exit(main())
