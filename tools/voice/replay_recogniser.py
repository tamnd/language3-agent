#!/usr/bin/env python3
"""A recogniser for `lhb voice` that repeats the answers of a recogniser on another computer, by the names of the clips.

It cannot know if a clip changed after that. When you make a clip again, let the recogniser hear it again.
"""

import argparse
import json
import pathlib
import sys


def answers(paths):
    rows = (json.loads(x) for p in paths for x in p.read_text(encoding="utf-8").splitlines() if x.strip())
    return {pathlib.PurePath(r["file"]).name: r for r in rows}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("heard", nargs="+", type=pathlib.Path, help="lines of JSON with `file`, `text` and `engine`")
    a = ap.parse_args(argv)
    heard = answers(a.heard)
    for row in sys.stdin:
        file = json.loads(row)["file"]
        if r := heard.get(pathlib.PurePath(file).name):
            print(json.dumps({"file": file, "text": r["text"], "engine": r["engine"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
