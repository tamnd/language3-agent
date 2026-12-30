#!/usr/bin/env python3
"""An engine for `lhb voice` that makes nothing: it takes the clips that another computer made, by their names."""

import argparse
import json
import pathlib
import shutil
import sys


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("folder", type=pathlib.Path, help="the clips, as vi-a1-u01-s01-s-f1.wav")
    a = ap.parse_args(argv)
    if not a.folder.is_dir():
        ap.error(f"{a.folder} is not a folder")
    for row in sys.stdin:
        out = pathlib.Path(json.loads(row)["out"])
        if (clip := a.folder / out.name).is_file():
            shutil.copyfile(clip, out)


if __name__ == "__main__":
    main()
