#!/usr/bin/env python3
"""Open a pull request for the branch of a folder, and wait until pull requests are merged.

`open` pushes the branch, opens the pull request with the reference to its issue, and turns on the automatic merge.
Without --go it shows the pull request and changes nothing. `wait` only reads.
"""

import argparse
import concurrent.futures
import json
import pathlib
import re
import subprocess
import sys
import time

import plan as p
from github import CommandError, GitHub, Shell, repository, run
from issues import Remote

PARTS = ("## Changes", "## Checks", "## Not checked")
STYLE = pathlib.Path(__file__).parents[2] / "scripts/style.py"
FAILED = ("FAILURE", "ERROR", "TIMED_OUT", "STARTUP_FAILURE")
EVENTS = ("com.github.pull_request.state.changed.v1", "com.github.pull_request.check_suite.status.changed.v1")


def text_faults(text):
    """What is wrong with the text of a pull request."""
    heads = [x.strip() for x in re.findall(r"^## .*$", text, re.M)]
    if not text.startswith(PARTS[0]) or [h for h in heads if h in PARTS] != list(PARTS):
        yield f"the text starts with `{PARTS[0]}` and has the parts {', '.join(f'`{x}`' for x in PARTS)} in this order"
    if re.search(r"^-[ \t]*$", text, re.M):
        yield "a line of a list is empty"


def first_line(tracking, issue="", complete=True):
    """The line that joins the pull request with the plan. GitHub closes the issue at the merge after `Closes`."""
    return f"Part of {tracking}." + (f" {'Closes' if complete else 'Part of'} {issue}." if issue else "")


def reference(repo, own, number):
    return f"#{number}" if repo == own else f"{repo}#{number}"


def open_pull(shell, gh, plan, key, title, labels, text, complete=True):
    """Open the pull request of the branch. It gives the address, or nothing in a dry run."""
    own = repository(shell.read("git", "remote", "get-url", "origin"))
    branch = shell.read("git", "branch", "--show-current")
    faults = list(text_faults(text))
    if branch in ("", "main"):
        faults.append("the folder is on `main` or on no branch: make a branch for the change")
    if shell.read("git", "status", "--porcelain"):
        faults.append("the folder has changes with no commit: commit them, or take them away")
    if shell.read("git", "rev-list", "--count", "origin/main..HEAD") == "0":
        faults.append("the branch has no commit that `origin/main` does not have")
    for path in shell.read("git", "diff", "--name-only", "-G^(<<<<<<<|>>>>>>>) ", "origin/main...HEAD").splitlines():
        faults.append(f"the file `{path}` has the marks of a merge conflict")
    faults += [f"the label `{x}` is not in the plan" for x in labels if x not in plan.labels]
    if faults:
        raise p.PlanError("\n".join(faults))

    milestone, issue = plan.find(key)
    remote = Remote(plan, gh)
    track = remote.need(plan.home, remote.tracking(milestone.version), f"the tracking issue of {milestone.version}")
    ref = ""
    if issue:
        row = remote.need(issue.repo, remote.issues(issue.repo).get(issue.title), f"the issue \"{issue.title}\"")
        ref = reference(plan.path(issue.repo), own, row["number"])
    body = first_line(reference(plan.path(plan.home), "", track["number"]), ref, complete) + "\n\n" + text
    short = next((k for k in plan.repos if plan.path(k) == own), None)
    there = remote.milestones(short).get(milestone.version) if short else None

    shell.do("git", "push", "-q", "-u", "origin", branch)
    command = ["gh", "pr", "create", "-R", own, "--base", "main", "--head", branch, "--title", title, "--body", body]
    for label in labels:
        command += ["--label", label]
    if there:
        command += ["--milestone", there["title"]]
    if not shell.go:
        print(f"would open in {own}:\n    branch: {branch}\n    title: {title}\n    labels: {', '.join(labels)}\n"
              f"    milestone: {there['title'] if there else 'none'}\n")
        print(body)
        return None
    address = shell.do(*command).splitlines()[-1]
    for turn in range(3):       # GitHub needs a moment before it accepts this for a new pull request
        try:
            shell.do("gh", "pr", "merge", address, "--auto", "--squash")
            break
        except CommandError as e:
            if turn == 2:
                print(f"the automatic merge is not on: {e}", file=sys.stderr)
            time.sleep(3)
    return address


def verdict(state):
    """`merged`, `closed`, `failed: <checks>`, or nothing when the pull request still waits."""
    if state["state"] in ("MERGED", "CLOSED"):
        return state["state"].lower()
    bad = [x.get("name") or x.get("context") or "?" for x in state.get("statusCheckRollup") or ()
           if (x.get("conclusion") or x.get("state")) in FAILED]
    return f"failed: {', '.join(sorted(set(bad)))}" if bad else None


def wait_one(address, minutes):
    """Listen to the events of a pull request and read its state after each one."""
    end = time.monotonic() + minutes * 60
    while True:
        # Start to listen first: an event between the two steps would be lost in the other order.
        ear = subprocess.Popen(["gh", "event", "listen", "--resource", address, "--event", ",".join(EVENTS),
                                "--timeout", "90s"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            time.sleep(4)
            result = verdict(json.loads(run("gh", "pr", "view", address, "--json", "state,statusCheckRollup")))
            if result:
                return result
            left = end - time.monotonic()
            if left <= 0:
                return f"no result after {minutes} minutes"
            if ear.poll() not in (None, 0, 8):      # this account cannot listen, so look again after some time
                time.sleep(min(left, 20))
            else:
                ear.wait()
        except CommandError as e:
            return f"failed: {e}"
        finally:
            ear.kill()
            ear.wait()


def wait(addresses, minutes=15):
    """The result of each pull request, as soon as there is one."""
    results = {}
    with concurrent.futures.ThreadPoolExecutor(len(addresses)) as pool:
        jobs = {pool.submit(wait_one, a, minutes): a for a in addresses}
        for job in concurrent.futures.as_completed(jobs):
            results[jobs[job]] = job.result()
            print(f"{jobs[job]} {job.result()}", flush=True)
    return results


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    o = sub.add_parser("open", help="open a pull request for the branch of a folder")
    o.add_argument("key", help="the issue as `v0.3.0|Build the lesson player`, or only the version of the milestone")
    o.add_argument("--title", required=True)
    o.add_argument("--label", action="append", required=True, help="one label; use the option again for more")
    o.add_argument("--body", required=True, type=pathlib.Path, help="a Markdown file that starts with `## Changes`")
    o.add_argument("--part", action="store_true", help="the issue stays open after the merge")
    o.add_argument("--dir", default=".", help="the folder of the repository or the worktree (this folder)")
    o.add_argument("--plan", default=p.FILE)
    o.add_argument("--go", action="store_true", help="push and open the pull request")
    w = sub.add_parser("wait", help="wait until pull requests are merged, or say why they are not")
    w.add_argument("address", nargs="+")
    w.add_argument("--minutes", type=float, default=15)
    a = ap.parse_args(argv)
    try:
        if a.cmd == "wait":
            return 0 if set(wait(a.address, a.minutes).values()) == {"merged"} else 1
        text = a.body.read_text(encoding="utf-8").strip() + "\n"
        style = subprocess.run([sys.executable, STYLE, a.body], capture_output=True, text=True).stdout
        if style:
            raise p.PlanError(style.rstrip())
        address = open_pull(Shell(a.dir, a.go), GitHub(a.go), p.load(a.plan), a.key, a.title, a.label, text, not a.part)
        print(address or "\nThis was a dry run. Add --go to push the branch and to open the pull request.")
    except (p.PlanError, CommandError, OSError) as e:
        print(f"pr: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
