#!/usr/bin/env python3
"""Bring the labels, milestones and issues on GitHub to the state of plan.toml, and report what is done.

Without --go a command shows what it would change, and changes nothing.
"""

import argparse
import contextlib
import fcntl
import os
import pathlib
import re
import sys
import tempfile
import time
import urllib.parse

import plan as p
from github import CommandError, GitHub

PULL = re.compile(r"https://github\.com/([^/]+/[^/]+)/pull/(\d+)")


class Remote:
    """What GitHub has. The tools keep no list of numbers: they find an issue by its title."""

    def __init__(self, plan, github):
        self.plan, self.gh = plan, github
        self._issues, self._milestones = {}, {}

    def issues(self, short):
        """The issues of a repository by title. Only a person of the project can give an issue a milestone, so an issue
        of another person with the same title does not count."""
        if short not in self._issues:
            rows = self.gh.get(f"repos/{self.plan.path(short)}/issues?state=all&per_page=100")
            rows = [r for r in rows if "pull_request" not in r and r.get("milestone")]
            self._issues[short] = {r["title"]: r for r in reversed(rows)}
        return self._issues[short]

    def milestones(self, short):
        """The milestones of a repository by version."""
        if short not in self._milestones:
            rows = self.gh.get(f"repos/{self.plan.path(short)}/milestones?state=all&per_page=100")
            self._milestones[short] = {r["title"].split(" ")[0]: r for r in rows}
        return self._milestones[short]

    def tracking(self, version):
        for title, row in self.issues(self.plan.home).items():
            if title.startswith(f"Milestone {version}: "):
                return row
        return None

    def need(self, short, found, what):
        """The newest state of one issue. A list can be some seconds old, so ask again for the one issue."""
        if not found:
            raise p.PlanError(f"{what} is not on GitHub: run `issues.py sync` first")
        return self.gh.get(f"repos/{self.plan.path(short)}/issues/{found['number']}")


def sync(plan, gh, old=None):
    """Make what is missing. With the plan before the change, also change the texts, titles and labels."""
    remote, home = Remote(plan, gh), plan.path(plan.home)

    def milestone(short, m):
        rows = remote.milestones(short)
        if m.version not in rows:
            rows[m.version] = gh.send("POST", f"repos/{plan.path(short)}/milestones", title=m.name, description=m.goal)
        return rows[m.version]["number"]

    def reference(short, row):
        return f"{plan.path(short)}#{row['number']}"

    tracking = {}
    for m in plan.milestones:
        row = remote.tracking(m.version)
        if not row:
            row = gh.send("POST", f"repos/{home}/issues", title=f"Milestone {m.version}: {m.title}", body=m.goal,
                          labels=["kind/tracking", "lang/all"], milestone=milestone(plan.home, m)) | {"body": ""}
        tracking[m.version] = row

    for m0, a, m1, b in p.changes(old, plan) if old else ():
        rows = remote.issues(a.repo)
        if b is None:
            if a.title in rows:
                print(f"note: {m0.version}|{a.title} is not in the plan now. Close it by hand, with a reason")
            continue
        row = rows.pop(a.title, None) or rows.get(b.title)
        if not row:
            continue        # the issue is new for GitHub, so the next step makes it
        rows[b.title] = row
        labels = [x["name"] for x in row["labels"] if x["name"] not in a.labels]
        body = p.issue_body(b, reference(plan.home, tracking[m1.version]), row["body"] or "", row["state"] == "closed")
        old_key, new_key = f"{m0.version}|{a.title}", f"{m1.version}|{b.title}"
        print(f"{old_key} -> {new_key}" if old_key != new_key else f"{old_key}: new text or labels")
        moved = {"milestone": milestone(b.repo, m1)} if m0.version != m1.version else {}
        gh.send("PATCH", f"repos/{plan.path(b.repo)}/issues/{row['number']}", title=b.title, body=body,
                labels=list(dict.fromkeys([*b.labels, *labels])), **moved)
        if moved:
            gh.send("POST", f"repos/{home}/issues/{tracking[m1.version]['number']}/sub_issues", sub_issue_id=row["id"],
                    replace_parent=True)
    for m in plan.milestones if old else ():
        before = next((x for x in old.milestones if x.version == m.version), m)
        if (before.title, before.goal) != (m.title, m.goal):
            for short in plan.repos:
                if m.version in remote.milestones(short):
                    number = remote.milestones(short)[m.version]["number"]
                    gh.send("PATCH", f"repos/{plan.path(short)}/milestones/{number}", title=m.name, description=m.goal)
            gh.send("PATCH", f"repos/{home}/issues/{tracking[m.version]['number']}",
                    title=f"Milestone {m.version}: {m.title}")

    for m in plan.milestones:
        track, rows = tracking[m.version], []
        for i in m.issues:
            row = remote.issues(i.repo).get(i.title)
            if not row:
                row = gh.send("POST", f"repos/{plan.path(i.repo)}/issues", title=i.title, labels=list(i.labels),
                              body=p.issue_body(i, reference(plan.home, track)), milestone=milestone(i.repo, m))
                gh.send("POST", f"repos/{home}/issues/{track['number']}/sub_issues", sub_issue_id=row["id"])
                if gh.go:
                    time.sleep(1)       # GitHub asks for one second between two new issues
            rows.append((row.get("state") == "closed", i.title, reference(i.repo, row)))
        body = p.tracking_body(m, rows)
        if body != (track.get("body") or "").replace("\r\n", "\n"):
            gh.send("PATCH", f"repos/{home}/issues/{track['number']}", body=body)

    known = {(i.repo, i.title) for m in plan.milestones for i in m.issues}
    for short in plan.repos:
        for title, row in remote.issues(short).items():
            is_tracking = short == plan.home and title.startswith("Milestone ")
            if row.get("state") == "open" and (short, title) not in known and not is_tracking:
                print(f"note: {reference(short, row)} \"{title}\" has a milestone and is not in the plan. "
                      "If the plan has a new title for it, use --old")


def done(plan, gh, key, say, pull=None):
    """The issue is complete: tick its boxes, close it, tick its line in the tracking issue and comment there."""
    m, issue = plan.find(key)
    prefix = ""
    if pull:
        found = PULL.fullmatch(pull)
        if not found:
            raise p.PlanError(f"{pull} is not the address of a pull request")
        if not gh.get(f"repos/{found[1]}/pulls/{found[2]}")["merged"]:
            raise p.PlanError(f"{pull} is not merged, so nothing is reported")
        prefix = f"{found[1]}#{found[2]}: "
    remote = Remote(plan, gh)
    track = remote.need(plan.home, remote.tracking(m.version), f"the tracking issue of {m.version}")
    if issue:
        row = remote.need(issue.repo, remote.issues(issue.repo).get(issue.title), f"the issue \"{issue.title}\"")
        gh.send("PATCH", f"repos/{plan.path(issue.repo)}/issues/{row['number']}", state="closed",
                state_reason="completed", body=p.tick_all(row["body"] or ""))
        body = p.tick_reference(track["body"] or "", f"{plan.path(issue.repo)}#{row['number']}")
        if body != track["body"]:
            gh.send("PATCH", f"repos/{plan.path(plan.home)}/issues/{track['number']}", body=body)
    gh.send("POST", f"repos/{plan.path(plan.home)}/issues/{track['number']}/comments", body=prefix + say)


def tick(plan, gh, key, starts, say):
    """A part of the issue is complete: tick single boxes and write a comment on it. The issue stays open."""
    _, issue = plan.find(key)
    if not issue:
        raise p.PlanError("name the issue, as `v0.3.0|Build the lesson player`")
    remote = Remote(plan, gh)
    row = remote.need(issue.repo, remote.issues(issue.repo).get(issue.title), f"the issue \"{issue.title}\"")
    body = row["body"] or ""
    for start in starts:
        body = p.tick(body, start)
    path = f"repos/{plan.path(issue.repo)}/issues/{row['number']}"
    gh.send("PATCH", path, body=body)
    gh.send("POST", f"{path}/comments", body=say)


def labels(plan, gh):
    """Each repository gets the labels of the plan. A label that is only on GitHub stays."""
    for short in plan.repos:
        path = f"repos/{plan.path(short)}/labels"
        there = {x["name"]: [x["color"], x["description"] or ""] for x in gh.get(f"{path}?per_page=100")}
        for name, (colour, about) in plan.labels.items():
            if name not in there:
                gh.send("POST", path, name=name, color=colour, description=about)
            elif there[name] != [colour, about]:
                gh.send("PATCH", f"{path}/{urllib.parse.quote(name, safe='')}", color=colour, description=about)
        for name in sorted(there.keys() - plan.labels.keys()):
            print(f"note: {plan.path(short)} has the label `{name}`, and the plan does not")


@contextlib.contextmanager
def alone():
    """Two runs at the same time would write over each other in the text of an issue, so the second one waits."""
    with open(pathlib.Path(tempfile.gettempdir(), f"language3-issues-{os.getuid()}.lock"), "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--plan", default=p.FILE, help="the file of the plan (plan.toml in this folder)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check", help="find faults in the plan, with no network")
    sub.add_parser("table", help="print the plan as Markdown, with no network")
    s = sub.add_parser("sync", help="make the milestones and issues that are missing")
    s.add_argument("--old", help="the plan before the change: then the issues with a change get the new text")
    lab = sub.add_parser("labels", help="bring the labels of all repositories to the plan")
    d = sub.add_parser("done", help="close an issue and report it in the tracking issue")
    d.add_argument("key", help="as `v0.3.0|Build the lesson player`, or only the version for a comment")
    d.add_argument("--pull", help="the address of the pull request. It must be merged")
    t = sub.add_parser("tick", help="tick single boxes of an issue that stays open")
    t.add_argument("key")
    t.add_argument("start", nargs="+", help="the first words of a box")
    for x in (d, t):
        x.add_argument("--say", required=True, help="the text of the comment")
    for x in (s, lab, d, t):
        x.add_argument("--go", action="store_true", help="change GitHub")
    a = ap.parse_args(argv)
    try:
        plan = p.load(a.plan)
        if a.cmd == "check":
            print(f"{len(plan.milestones)} milestones, {sum(len(m.issues) for m in plan.milestones)} issues, no faults")
            return 0
        if a.cmd == "table":
            print(p.table(plan))
            return 0
        gh = GitHub(a.go)
        with alone():
            if a.cmd == "sync":
                sync(plan, gh, p.load(a.old) if a.old else None)
            elif a.cmd == "labels":
                labels(plan, gh)
            elif a.cmd == "done":
                done(plan, gh, a.key, a.say, a.pull)
            else:
                tick(plan, gh, a.key, a.start, a.say)
    except (p.PlanError, CommandError) as e:
        print(f"issues: {e}", file=sys.stderr)
        return 1
    if not a.go:
        print("This was a dry run. Add --go to change GitHub.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
