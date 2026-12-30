#!/usr/bin/env python3
"""List the messages of one topic with the sentences that use them, to see what the languages share.

A line with `*` is a message that fewer than two languages use. The end of the list has the messages that have the
same text for a learner: perhaps one of them is enough.
"""

import argparse
import collections
import sys

from lhb.data import Courses, find_root


def uses(courses, topic):
    """{message: [(language, id of the sentence, text)]} from the units with this topic."""
    out = collections.defaultdict(list)
    for code, part in courses.languages.items():
        for unit in part["units"].values():
            if unit.data.get("topic") == topic:
                for s in unit.data["sentences"]:
                    if s.get("says"):
                        out[s["says"]].append((code, s["id"], s["text"]))
    return out


def texts(courses, topic):
    """{language of the learner: {message: text}}"""
    files = {code: part["topics"].get(topic) for code, part in courses.languages.items()}
    return {code: f.data.get("messages", {}) for code, f in files.items() if f}


def report(courses, topic):
    if topic not in courses.topics:
        raise ValueError(f"core/topics/{topic}.yaml does not exist. The topics: {', '.join(courses.topics)}")
    used, read = uses(courses, topic), texts(courses, topic)
    for message, meaning in courses.topics[topic].data["messages"].items():
        rows = used.get(message, [])
        yield f"{'  ' if len({code for code, *_ in rows}) > 1 else '* '}{message}: {meaning}"
        yield from (f"      {code}: {found[message]}" for code, found in read.items() if found.get(message))
        yield from (f"      {name}: {text}" for _, name, text in rows)
    for code, found in read.items():
        same = collections.defaultdict(list)
        for message, text in found.items():
            if text:
                same[text].append(message)
        yield from (f"the same text in {code}: {', '.join(names)}: {text}" for text, names in same.items()
                    if len(names) > 1)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("topic", help="as order-food")
    ap.add_argument("--courses", default=".", help="a copy of language3-courses (this folder)")
    a = ap.parse_args(argv)
    try:
        for line in report(Courses(find_root(a.courses)), a.topic):
            print(line)
    except ValueError as e:
        print(f"shared_messages: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
