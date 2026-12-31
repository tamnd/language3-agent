#!/usr/bin/env python3
"""Make a release of a repository: join the change notes, merge them, set the tag and wait for the release.

Without --go it checks the version and shows the steps. When a run stops after the merge, the same command goes on
with the tag.
"""

import argparse
import json
import pathlib
import re
import sys
import time

import plan as p
from github import CommandError, GitHub, Shell, repository
from pr import open_pull, wait
from update_branch import book_links

TEXT = """## Changes

- The notes of `changes/` are now the section {version} of `CHANGELOG.md`.

## Checks

- The CI of this pull request runs `scripts/ci.sh`. The pull request merges only when it passes.

## Not checked

- The release workflow runs after the merge, when the tag exists.
"""


def latest(tags):
    """The highest version in a list of tags, or nothing. Tags of another form do not count."""
    return max((t for t in tags if p.VERSION.fullmatch(t)), key=p.order, default=None)


def follows(old, new):
    """Is `new` the next patch, minor or major version after `old`? The first release can have each number."""
    if old is None:
        return True
    a, b, c = p.order(old)
    return p.order(new) in ((a, b, c + 1), (a, b + 1, 0), (a + 1, 0, 0))


def set_version(folder, number):
    """Write the version into the files of a Python program or an npm package. It gives the files that changed."""
    changed = []

    def put(path, pattern, count):
        if not path.is_file():
            return
        text = path.read_text(encoding="utf-8")
        new = re.sub(pattern, lambda m: m[1] + number + m[2], text, count=count, flags=re.M)
        if new != text:
            path.write_text(new, encoding="utf-8")
            changed.append(path.name)

    for path in sorted(folder.glob("*/__init__.py")):
        put(path, r'^(__version__ = ")[^"]*(")', 1)
    put(folder / "package.json", r'^(  "version": ")[^"]*(")', 1)
    # The lock file has the version of the package two times: at the top, and in the first entry of `packages`.
    put(folder / "package-lock.json", r'\A(\{\n  "name": "[^"]*",\n  "version": ")[^"]*(")', 1)
    put(folder / "package-lock.json", r'(\n    "": \{\n      "name": "[^"]*",\n      "version": ")[^"]*(")', 1)
    return list(dict.fromkeys(changed))


def release(shell, gh, plan, version, milestone, minutes):
    number = version.removeprefix("v")
    p.order(version)
    plan.milestone(milestone)
    if shell.read("git", "status", "--porcelain"):
        raise p.PlanError("the folder has changes with no commit")
    shell.read("git", "fetch", "-q", "--tags", "origin")
    name = repository(shell.read("git", "remote", "get-url", "origin"))
    tags = shell.read("git", "tag", "--list", "v*").split()
    if version in tags:
        raise p.PlanError(f"the tag {version} exists")
    if not follows(latest(tags), version):
        raise p.PlanError(f"the last release is {latest(tags)}, and {version} cannot come after it")
    print(f"{name}: {latest(tags) or 'no release'} -> {version}")

    section = f"## [{number}] - "
    if section not in shell.read("git", "show", "origin/main:CHANGELOG.md"):
        files = shell.read("git", "ls-tree", "--name-only", "origin/main", "changes/").splitlines()
        notes = [f for f in files if not f.endswith("README.md")]
        if not notes:
            raise p.PlanError("changes/ has no note, so there is nothing to release")
        print(f"{len(notes)} files with notes: {', '.join(pathlib.PurePath(f).stem for f in notes)}")
        merge(shell, gh, plan, version, milestone, minutes)
        shell.do("git", "fetch", "-q", "origin")
    if not shell.go:
        shell.do("git", "tag", "-s", version, "-m", f"{name.split('/')[1]} {version}", "<the merged commit>")
        shell.do("git", "push", "-q", "origin", version)
        print("would wait for the workflow release.yml")
        return
    # The tag goes to the commit that brought the section, also when `main` has newer commits now.
    commit = shell.read("git", "log", "-1", "--format=%H", f"-S{section}", "origin/main", "--", "CHANGELOG.md")
    shell.do("git", "tag", "-s", version, "-m", f"{name.split('/')[1]} {version}", commit)
    shell.do("git", "push", "-q", "origin", version)
    print(watch(shell, name, version))


def merge(shell, gh, plan, version, milestone, minutes):
    """The pull request that moves the notes into CHANGELOG.md."""
    number, branch = version.removeprefix("v"), f"release-{version.removeprefix('v')}"
    if not shell.go:
        for step in (f"make the branch {branch} from origin/main", f"run python3 scripts/changes.py join {number}",
                     f"write {number} into the files that have the version",
                     "write the table of the books into the README, when the repository has one",
                     f"open and merge \"Release {number}\""):
            print(f"would {step}")
        return
    before = shell.read("git", "branch", "--show-current") or shell.read("git", "rev-parse", "HEAD")
    shell.do("git", "switch", "-q", "--no-track", "-c", branch, "origin/main")
    try:
        shell.do(sys.executable, "scripts/changes.py", "join", number)
        set_version(pathlib.Path(shell.folder), number)
        book_links(shell.folder)
        shell.do("git", "add", "-A")
        shell.do("git", "commit", "-q", "-m", f"Release {number}")
        address = open_pull(shell, gh, plan, milestone, f"Release {number}", ["kind/ci"], TEXT.format(version=number))
        if wait([address], minutes)[address] != "merged":
            raise p.PlanError(f"{address} is not merged, so there is no tag. When it is merged, run this command again")
    except (p.PlanError, CommandError):
        print(f"the folder is on the branch {branch}. Before you try again, go back with `git switch {before}` "
              f"and remove the branch", file=sys.stderr)
        raise
    shell.do("git", "switch", "-q", *([] if not re.fullmatch(r"[0-9a-f]{40}", before) else ["--detach"]), before)
    shell.do("git", "branch", "-q", "-D", branch)


def watch(shell, name, version):
    """Wait for the workflow of the tag, and name the files of the release."""
    for _ in range(12):
        time.sleep(5)
        rows = json.loads(shell.read("gh", "run", "list", "-R", name, "--workflow", "release.yml", "--branch", version,
                                     "--limit", "1", "--json", "databaseId"))
        if rows:
            break
    else:
        raise p.PlanError(f"the tag {version} is on GitHub, and the workflow release.yml did not start in a minute")
    run = str(rows[0]["databaseId"])
    try:
        shell.read("gh", "run", "watch", run, "-R", name, "--exit-status", "--interval", "10")
    except CommandError:
        log = shell.read("gh", "run", "view", run, "-R", name, "--log-failed").splitlines()[-20:]
        raise p.PlanError("\n".join(["the release workflow failed", *log])) from None
    found = json.loads(shell.read("gh", "release", "view", version, "-R", name, "--json", "url,assets"))
    return "\n".join([found["url"], *(f"  {x['name']}" for x in found["assets"])])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("version", help="as v0.1.4")
    ap.add_argument("--milestone", required=True, help="the milestone that is open now, as v0.2.0")
    ap.add_argument("--dir", default=".", help="the folder of the repository or the worktree (this folder)")
    ap.add_argument("--plan", default=p.FILE)
    ap.add_argument("--minutes", type=float, default=30, help="how long to wait for the merge")
    ap.add_argument("--go", action="store_true", help="make the release")
    a = ap.parse_args(argv)
    try:
        release(Shell(a.dir, a.go), GitHub(a.go), p.load(a.plan), a.version, a.milestone, a.minutes)
    except (p.PlanError, CommandError) as e:
        print(f"release: {e}", file=sys.stderr)
        return 1
    if not a.go:
        print("This was a dry run. Add --go to make the release.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
