#!/usr/bin/env python3
"""Run a command of a repository on the host, with the files of a worktree as they are now, also with no commit.

The host gets its own clone, so a script that reads the history of Git works. `python3 tools/preview/remote.py
../language3-handbook scripts/ci.sh` runs the checks of the handbook. The README says how to choose the host.
"""

import argparse
import pathlib
import re
import shlex
import subprocess
import sys

from host import Host


def public(address):
    """The address of a repository on GitHub that needs no key."""
    found = re.fullmatch(r"(?:git@|ssh://git@|https://)github\.com[:/]([\w.-]+/[\w.-]+?)(?:\.git)?/?", address)
    return f"https://github.com/{found[1]}.git" if found else address


def prepare(address):
    """The script that makes the clone, or brings it to the newest `main`."""
    return f"""[ -d .git ] || git clone -q {shlex.quote(address)} .
git fetch -q --tags origin
git checkout -q -f --detach origin/main"""


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("worktree", type=pathlib.Path, help="the folder of the repository on this computer")
    ap.add_argument("command", help="the command, one text for bash: \"ALL=1 scripts/build.sh\"")
    ap.add_argument("--fetch", metavar="FOLDER", help="copy this folder of the host back into the worktree after it")
    ap.add_argument("--name", help="the folder on the host (the name of the worktree)")
    a = ap.parse_args(argv)
    tree = a.worktree.resolve()
    folder = f"work/{a.name or tree.name}"
    try:
        host = Host.from_environment()
        address = subprocess.run(["git", "-C", str(tree), "remote", "get-url", "origin"], check=True,
                                 stdout=subprocess.PIPE, text=True).stdout.strip()
        if host.run(folder, prepare(public(address))):
            return 1
        host.send(tree, folder)
        # The files of the worktree change the clone, so Git there shows them as changes with no commit.
        status = host.run(folder, f"nice bash -c {shlex.quote(a.command)}", heavy=True)
        if a.fetch and not status:
            host.fetch(f"{folder}/{a.fetch}", tree / a.fetch)
    except (OSError, ValueError, subprocess.CalledProcessError) as e:
        print(f"remote: {e}", file=sys.stderr)
        return 1
    return status


if __name__ == "__main__":
    sys.exit(main())
