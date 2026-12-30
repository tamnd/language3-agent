"""Read the plan of the project, find its faults, and write the texts of its issues. Nothing here uses the network."""

import dataclasses
import itertools
import pathlib
import re
import tomllib

FILE = pathlib.Path(__file__).with_name("plan.toml")
VERSION = re.compile(r"v(\d+)\.(\d+)\.(\d+)")
BOX = re.compile(r"^- \[([ xX])\] (.*)$", re.M)
RULES = ("The milestone is complete when each line of the checklist is complete. After each merged pull request we "
         "update the checklist and write a comment here. Patch versions come out while the milestone is open. "
         "The version {version} comes out at the end.")


class PlanError(ValueError):
    pass


@dataclasses.dataclass(frozen=True)
class Issue:
    repo: str       # the short name of the repository
    title: str
    labels: tuple
    text: str
    done: tuple     # one line for each thing that must be true at the end


@dataclasses.dataclass(frozen=True)
class Milestone:
    version: str
    title: str
    goal: str
    issues: tuple

    @property
    def name(self):
        return f"{self.version} {self.title}"


@dataclasses.dataclass(frozen=True)
class Plan:
    owner: str
    home: str       # the short name of the repository with the tracking issues
    repos: dict
    labels: dict
    milestones: tuple

    def path(self, short):
        """The name of a repository on GitHub, as `owner/name`."""
        return f"{self.owner}/{self.repos[short]}"

    def milestone(self, version):
        for m in self.milestones:
            if m.version == version:
                return m
        raise PlanError(f"the plan has no milestone {version}")

    def find(self, key):
        """The milestone and the issue of a key as `v0.3.0|Build the lesson player`. With no title there is no issue."""
        version, _, title = key.partition("|")
        milestone = self.milestone(version)
        if not title:
            return milestone, None
        for issue in milestone.issues:
            if issue.title == title:
                return milestone, issue
        raise PlanError(f"the milestone {version} has no issue \"{title}\" in the plan")


def order(version):
    """The version as numbers, so that v0.10.0 comes after v0.9.0."""
    m = VERSION.fullmatch(version)
    if not m:
        raise PlanError(f"{version} is not a version as v0.1.2")
    return tuple(map(int, m.groups()))


def parse(text):
    try:
        d = tomllib.loads(text)
        milestones = tuple(
            Milestone(m["version"], m["title"], m["goal"], tuple(
                Issue(i["repo"], i["title"], tuple(i["labels"]), i["text"], tuple(i["done"]))
                for i in m.get("issues", ())))
            for m in d["milestones"])
        plan = Plan(d["owner"], d["home"], d["repos"], d["labels"], milestones)
    except tomllib.TOMLDecodeError as e:
        raise PlanError(f"the plan is not correct TOML: {e}") from None
    except (KeyError, TypeError) as e:
        raise PlanError(f"a part of the plan is missing or has the wrong form: {e}") from None
    found = list(faults(plan))
    if found:
        raise PlanError("\n".join(found))
    return plan


def load(path=FILE):
    try:
        return parse(pathlib.Path(path).read_text(encoding="utf-8"))
    except OSError as e:
        raise PlanError(f"cannot read the plan: {e}") from None


def faults(plan):
    if plan.home not in plan.repos:
        yield f"home: `{plan.home}` is not in [repos]"
    for name, value in plan.labels.items():
        if not (isinstance(value, list) and len(value) == 2 and re.fullmatch(r"[0-9a-f]{6}", value[0])):
            yield f"label {name}: write a colour as \"fbca04\" and a description"
    try:
        for a, b in itertools.pairwise(plan.milestones):
            if order(a.version) >= order(b.version):
                yield f"{b.version} stands after {a.version}, and it is not a later version"
        if len(plan.milestones) == 1:
            order(plan.milestones[0].version)
    except PlanError as e:
        yield str(e)
    seen = set()
    for m in plan.milestones:
        for i in m.issues:
            where = f"{m.version}|{i.title}"
            if i.repo not in plan.repos:
                yield f"{where}: the repository `{i.repo}` is not in [repos]"
            if (i.repo, i.title) in seen:
                yield f"{where}: the repository has two issues with this title"
            seen.add((i.repo, i.title))
            for label in i.labels:
                if label not in plan.labels:
                    yield f"{where}: the label `{label}` is not in [labels]"
            if not i.done:
                yield f"{where}: `done` is empty, so nobody can say when the issue is complete"


# The texts of GitHub

def boxes(body):
    """The boxes of a text as (ticked, line)."""
    return [(m[1] != " ", m[2].strip()) for m in BOX.finditer(body)]


def issue_body(issue, tracking, before="", complete=False):
    """The text of an issue. A box that is ticked in the text `before` stays ticked."""
    ticked = {line for on, line in boxes(before) if on}
    lines = [f"- [{'x' if complete or x in ticked else ' '}] {x}" for x in issue.done]
    return "\n".join([issue.text, "", "## Done when", "", *lines, "", f"Part of {tracking}."])


def tracking_body(milestone, rows):
    """The text of the tracking issue. `rows` has (complete, title, reference) for each issue."""
    lines = [f"- [{'x' if complete else ' '}] {title}: {ref}" for complete, title, ref in rows]
    return "\n".join([milestone.goal, "", "## Checklist", "", *lines, "", "## Rules", "",
                      RULES.format(version=milestone.version)])


def tick(body, start):
    """Tick the one open box that starts with these words."""
    found = [m for m in BOX.finditer(body) if m[1] == " " and m[2].startswith(start)]
    if len(found) != 1:
        raise PlanError(f"{len(found) or 'no'} open boxes start with \"{start}\", and it must be one")
    at = found[0].start(1)
    return body[:at] + "x" + body[at + 1:]


def tick_all(body):
    return BOX.sub(r"- [x] \2", body)


def tick_reference(body, ref):
    """Tick the line of the checklist that ends with this reference, as `owner/name#12`."""
    return re.sub(rf"^- \[ \] (.*: {re.escape(ref)}\s*)$", r"- [x] \1", body, flags=re.M)


# A change of the plan

def changes(old, new):
    """What is different: (milestone before, issue before, milestone after, issue after).

    The same title in the same repository is the same issue. An issue with a new title takes the place of the first
    issue of its milestone and its repository that has no other partner. An issue before with no partner has None after.
    """
    before = {(i.repo, i.title): (m, i) for m in old.milestones for i in m.issues}
    after = {(i.repo, i.title): (m, i) for m in new.milestones for i in m.issues}
    out = [(*before[k], *after[k]) for k in before if k in after]
    fresh = [v for k, v in after.items() if k not in before]
    for k, (m, i) in before.items():
        if k in after:
            continue
        partner = next(((n, j) for n, j in fresh if (n.version, j.repo) == (m.version, i.repo)), None)
        if partner:
            fresh.remove(partner)
        out.append((m, i, *(partner or (None, None))))
    return [x for x in out if x[1] != x[3] or x[0].version != x[2].version]


def table(plan):
    """The plan as Markdown, with one table for each milestone."""
    out = []
    for m in plan.milestones:
        out += [f"## {m.name}", "", m.goal, "", "| Issue | Repository | Done when |", "| --- | --- | --- |"]
        out += [f"| {i.title} | {plan.repos[i.repo]} | {'. '.join(i.done)}. |".replace("\n", " ") for i in m.issues]
        out.append("")
    return "\n".join(out).rstrip()
