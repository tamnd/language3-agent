"""The tools of tools/project: the plan, the boxes, the order of versions, and a dry run that sends nothing."""

import hashlib
import json
import pathlib
import shutil
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "tools/project"))

import github  # noqa: E402
import issues  # noqa: E402
import plan as p  # noqa: E402
import pr  # noqa: E402
import progress  # noqa: E402
import regular  # noqa: E402
import release  # noqa: E402
import unit_text  # noqa: E402
import update_branch  # noqa: E402

from lhb.data import Courses  # noqa: E402

PLAN = """
owner = "someone"
home = "site"
[repos]
site = "project"
app = "project-app"
[labels]
"kind/app" = ["006b75", "The app"]
"kind/tracking" = ["000000", "The checklist of one milestone"]

[[milestones]]
version = "v0.9.0"
title = "First"
goal = "A person can start."
[[milestones.issues]]
repo = "app"
title = "Show a page"
labels = ["kind/app"]
text = "The page is the start."
done = ["The page is there", "The page is fast"]

[[milestones]]
version = "v0.10.0"
title = "Second"
goal = "A person can go on."
"""
MORE = """
[[milestones.issues]]
repo = "app"
title = "Save the page"
labels = ["kind/app"]
text = "The learner comes back."
done = ["It is there after a restart"]
"""


class Hub:
    """GitHub in the memory: it keeps what a tool sends."""

    go = True

    def __init__(self):
        self.lists, self.sent = {}, []

    def get(self, path):
        path = path.split("?")[0]
        if path in self.lists:
            return self.lists[path]
        folder, _, number = path.rpartition("/")
        if number.isdigit():
            return next(x for x in self.lists[folder] if x["number"] == int(number))
        return []

    def send(self, method, path, **data):
        self.sent.append((method, path, data))
        folder, _, last = path.rpartition("/")
        if method == "PATCH":
            row = self.get(path)
            row.update({k: [{"name": x} for x in v] if k == "labels" else v for k, v in data.items()})
            return row
        if last not in ("issues", "milestones"):
            return {}
        rows = self.lists.setdefault(path, [])
        row = {"number": len(rows) + 1, "id": 100 + len(self.sent), "state": "open", **data}
        row["labels"] = [{"name": x} for x in data.get("labels", ())]
        rows.append(row)
        return row


@pytest.fixture
def hub(monkeypatch):
    monkeypatch.setattr(issues.time, "sleep", lambda s: None)
    hub = Hub()
    issues.sync(p.parse(PLAN), hub)
    hub.sent.clear()
    return hub


def body(hub, repo, number):
    return hub.get(f"repos/someone/{repo}/issues/{number}")["body"]


def test_the_plan_of_the_project_has_no_faults():
    plan = p.load()
    assert plan.find("v0.3.0|Build the lesson player")[1].repo == "app"
    assert "| Build the lesson player | language3-app |" in p.table(plan)


@pytest.mark.parametrize("old, new, message", [
    ('repo = "app"', 'repo = "game"', "the repository `game` is not in [repos]"),
    ('labels = ["kind/app"]', 'labels = ["kind/ap"]', "the label `kind/ap` is not in [labels]"),
    ('done = ["The page is there", "The page is fast"]', "done = []", "`done` is empty"),
    ('"v0.10.0"', '"v0.8.0"', "v0.8.0 stands after v0.9.0"),
    ('"v0.10.0"', '"0.10"', "0.10 is not a version"),
    ('"006b75"', '"green"', "write a colour"),
    ('title = "Show a page"', "", "missing"),
    ('owner = "someone"', "owner = someone", "not correct TOML"),
])
def test_a_fault_in_the_plan_is_found(old, new, message):
    with pytest.raises(p.PlanError, match=message.replace("[", r"\[")):
        p.parse(PLAN.replace(old, new))


def test_a_key_names_a_milestone_and_an_issue():
    plan = p.parse(PLAN)
    assert plan.find("v0.10.0") == (plan.milestones[1], None)
    for key in ("v0.9.0|Another page", "v0.11.0", "v0.10.0|Show a page"):
        with pytest.raises(p.PlanError):
            plan.find(key)


def test_versions_have_the_order_of_their_numbers():
    assert release.latest(["v0.1.9", "v0.1.10", "v0.1.2", "vnext", "v0.2.0-rc1"]) == "v0.1.10"
    assert release.latest([]) is None
    assert release.follows(None, "v0.0.1")
    for new in ("v0.1.11", "v0.2.0", "v1.0.0"):
        assert release.follows("v0.1.10", new)
    for new in ("v0.1.10", "v0.1.12", "v0.1.9", "v0.2.1", "v0.3.0", "v1.0.1"):
        assert not release.follows("v0.1.10", new)


def test_one_box_is_ticked():
    text = "- [ ] It works\r\n- [ ] It works on a phone\r\n- [x] It is fast"
    assert p.tick(text, "It works on") == text.replace("[ ] It works on", "[x] It works on")
    for start in ("It works", "It is fast", "Nothing"):     # two boxes, a ticked box, no box
        with pytest.raises(p.PlanError):
            p.tick(text, start)
    assert p.boxes(p.tick_all(text)) == [(True, "It works"), (True, "It works on a phone"), (True, "It is fast")]


def test_the_line_of_one_issue_is_ticked():
    text = "- [ ] One: a/b#1\n- [ ] Eleven: a/b#11\n- [ ] Other: a/bb#1"
    assert p.tick_reference(text, "a/b#1") == text.replace("[ ] One", "[x] One")


def test_sync_makes_all_and_then_has_nothing_to_do(hub):
    assert body(hub, "project-app", 1).endswith(
        "- [ ] The page is there\n- [ ] The page is fast\n\nPart of someone/project#1.")
    assert "- [ ] Show a page: someone/project-app#1\n" in body(hub, "project", 1)
    issues.sync(p.parse(PLAN), hub)
    assert hub.sent == []


def test_a_new_title_changes_the_old_issue_and_keeps_its_boxes(hub):
    plan = p.parse(PLAN)
    issues.tick(plan, hub, "v0.9.0|Show a page", ["The page is there"], "The page is there now.")
    hub.get("repos/someone/project-app/issues/1")["labels"].append({"name": "state/blocked"})
    new = p.parse(PLAN.replace("Show a page", "Show two pages").replace("is fast", "is very fast"))
    issues.sync(new, hub, plan)
    assert len(hub.get("repos/someone/project-app/issues")) == 1
    row = hub.get("repos/someone/project-app/issues/1")
    assert row["title"] == "Show two pages"
    assert p.boxes(row["body"]) == [(True, "The page is there"), (False, "The page is very fast")]
    assert [x["name"] for x in row["labels"]] == ["kind/app", "state/blocked"]
    assert "Show two pages: someone/project-app#1" in body(hub, "project", 1)


def test_an_issue_can_move_and_a_new_one_can_come(hub):
    head, _, rest = PLAN.partition("[[milestones.issues]]")
    issue, _, second = rest.partition("\n\n[[milestones]]")
    new = p.parse(f"{head}{MORE}\n[[milestones]]{second}\n[[milestones.issues]]{issue}")
    issues.sync(new, hub, p.parse(PLAN))
    moved, made = hub.get("repos/someone/project-app/issues")
    assert (moved["title"], moved["milestone"], made["title"]) == ("Show a page", 2, "Save the page")
    assert "Save the page" in body(hub, "project", 1) and "Show a page" not in body(hub, "project", 1)
    assert "Show a page" in body(hub, "project", 2)


def test_done_closes_the_issue_and_reports_it(hub):
    issues.done(p.parse(PLAN), hub, "v0.9.0|Show a page", "The page is there.")
    row = hub.get("repos/someone/project-app/issues/1")
    assert row["state"] == "closed" and "[ ]" not in row["body"]
    assert "- [x] Show a page: someone/project-app#1" in body(hub, "project", 1)
    assert hub.sent[-1] == ("POST", "repos/someone/project/issues/1/comments", {"body": "The page is there."})


def test_done_stops_when_the_pull_request_is_not_merged(hub):
    hub.lists["repos/someone/project-app/pulls"] = [{"number": 7, "merged": False}]
    with pytest.raises(p.PlanError, match="is not merged"):
        issues.done(p.parse(PLAN), hub, "v0.9.0|Show a page", "Text.", "https://github.com/someone/project-app/pull/7")
    assert hub.sent == []


def test_an_issue_of_another_person_does_not_count(hub):
    hub.lists["repos/someone/project-app/issues"].append({"title": "Show a page", "number": 9, "milestone": None})
    assert issues.Remote(p.parse(PLAN), hub).issues("app")["Show a page"]["number"] == 1


def test_a_dry_run_sends_nothing(capsys, monkeypatch, tmp_path):
    def run(*args, stdin=None, **more):
        assert args[:2] == ("gh", "api") and "-X" not in args and stdin is None
        return "[[]]"

    monkeypatch.setattr(github, "run", run)
    path = tmp_path / "plan.toml"
    path.write_text(PLAN, encoding="utf-8")
    assert issues.main(["--plan", str(path), "sync"]) == 0
    assert issues.main(["--plan", str(path), "labels"]) == 0
    out = capsys.readouterr().out
    assert "would send: POST repos/someone/project-app/issues\n    title: Show a page" in out
    assert "sent: POST" not in out.replace("would send", "") and "This was a dry run" in out


@pytest.mark.parametrize("address", ["git@github.com:a/b-c.git", "https://github.com/a/b-c", "https://github.com/a/b-c.git"])
def test_the_name_comes_from_the_address(address):
    assert github.repository(address) == "a/b-c"


def test_the_text_of_a_pull_request():
    good = "## Changes\n\n- One.\n\n## Checks\n\n- Two.\n\n## Not checked\n\n- Three.\n"
    assert not list(pr.text_faults(good))
    for bad in (good.replace("## Checks", "## Tests"), "Hello.\n" + good, good.replace("- Two.", "-"), ""):
        assert list(pr.text_faults(bad))
    assert pr.first_line("a/b#1", "#2") == "Part of a/b#1. Closes #2."
    assert pr.first_line("a/b#1", "#2", complete=False) == "Part of a/b#1. Part of #2."
    assert pr.reference("a/b", "a/b", 3) == "#3" and pr.reference("a/c", "a/b", 3) == "a/c#3"


@pytest.mark.parametrize("state, checks, result", [
    ("MERGED", [], "merged"), ("CLOSED", [], "closed"), ("OPEN", None, None),
    ("OPEN", [{"name": "ci", "conclusion": ""}], None),
    ("OPEN", [{"name": "audit", "conclusion": "SUCCESS"}, {"name": "ci", "conclusion": "FAILURE"}], "failed: ci"),
    ("OPEN", [{"context": "old", "state": "ERROR"}], "failed: old"),
])
def test_the_result_of_a_pull_request(state, checks, result):
    assert pr.verdict({"state": state, "statusCheckRollup": checks}) == result


def git(folder, *args):
    setup = "user.name=x", "user.email=x@example.invalid", "commit.gpgsign=false", "tag.gpgsign=false"
    options = [part for s in setup for part in ("-c", s)]
    subprocess.run(["git", *options, *args], cwd=folder, check=True, capture_output=True)


@pytest.fixture
def clone(tmp_path):
    """A repository with a release and a new note, and `origin/main` with the same commit."""
    folder = tmp_path / "clone"
    (folder / "changes").mkdir(parents=True)
    (folder / "CHANGELOG.md").write_text("# Changelog\n\n## [0.1.9] - 2026-01-01\n", encoding="utf-8")
    (folder / "changes/7.md").write_text("- Added: A page.\n", encoding="utf-8")
    git(folder, "init", "-q", "-b", "main")
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "-m", "Start")
    git(folder, "tag", "v0.1.9")
    git(folder, "remote", "add", "origin", "https://github.com/someone/project-app.git")
    git(folder, "update-ref", "refs/remotes/origin/main", "HEAD")
    return folder


class Local(github.Shell):
    """Commands with no network."""

    def read(self, *args):
        return "" if args[:2] == ("git", "fetch") else super().read(*args)


def test_the_dry_run_of_a_pull_request(clone, hub, capsys):
    plan, text = p.parse(PLAN), "## Changes\n\n- One.\n\n## Checks\n\n- Two.\n\n## Not checked\n\n- Three.\n"
    args = (Local(clone), hub, plan, "v0.9.0|Show a page", "Show a page", ["kind/app"], text)
    with pytest.raises(p.PlanError, match="on `main`"):
        pr.open_pull(*args)
    git(clone, "switch", "-q", "-c", "page")
    (clone / "page.txt").write_text("page", encoding="utf-8")
    with pytest.raises(p.PlanError, match="changes with no commit"):
        pr.open_pull(*args)
    git(clone, "add", "-A")
    git(clone, "commit", "-q", "-m", "Page")
    (clone / "page.txt").write_text("<<<<<<< HEAD\npage\n=======\n>>>>>>> origin/main\n", encoding="utf-8")
    git(clone, "commit", "-q", "-a", "-m", "Marks")
    with pytest.raises(p.PlanError, match="`page.txt` has the marks of a merge conflict"):
        pr.open_pull(*args)
    git(clone, "revert", "--no-edit", "HEAD")
    assert pr.open_pull(*args) is None
    out = capsys.readouterr().out
    assert "would run: git push -q -u origin page" in out and "milestone: v0.9.0 First" in out
    assert "Part of someone/project#1. Closes #1.\n\n## Changes" in out and hub.sent == []


def test_the_dry_run_of_a_release(clone, hub, capsys):
    plan = p.parse(PLAN)
    release.release(Local(clone), hub, plan, "v0.1.10", "v0.9.0", 1)
    out = capsys.readouterr().out
    assert "someone/project-app: v0.1.9 -> v0.1.10\n1 files with notes: 7\n" in out
    assert "would run: git push -q origin v0.1.10" in out
    for version, message in (("v0.1.9", "exists"), ("v0.3.0", "cannot come after"), ("0.2", "is not a version")):
        with pytest.raises(p.PlanError, match=message):
            release.release(Local(clone), hub, plan, version, "v0.9.0", 1)


def test_a_regular_release_needs_a_note(clone, hub, capsys, tmp_path):
    plan = p.parse(PLAN)
    assert regular.one_round(Local(clone), hub, plan, "v0.9.0", tmp_path, 1, 1)
    out = capsys.readouterr().out
    assert "someone/project-app: v0.1.9 -> v0.1.10" in out and "would bring the books of v0.1.10" in out
    assert "would run: gh workflow run refresh.yml -R tamnd/language3" in out and hub.sent == []
    assert not regular.one_round(Local(clone), hub, plan, "v0.9.0", tmp_path, 1, 2)
    assert capsys.readouterr().out == "v0.1.9: 1 new notes, so no release\n"


def test_the_units_of_a_release_tick_the_boxes():
    def release(*parts):
        return progress.Books(f"books/la/{part}/{n:02}.{kind}"
                              for part, last, kind in parts for n in range(1, last + 1))

    old = release(("en/a1", 20, "md"), ("en/b1-1", 18, "md"), ("vi/a1", 10, "md"))
    new = release(("en/a1", 20, "md"), ("en/b1-1", 18, "md"), ("en/b1-2", 18, "md"), ("vi/a1", 20, "txt"),
                  ("en/f2", 20, "md"), ("vi/f2", 19, "md"))
    new.plans = progress.Books(["books/la/story-b2.md"]).plans
    assert list(progress.news("la", old, new)) == [
        "A1 for Vietnamese speakers: units 11 to 20", "B1 for English speakers, book 2: units 1 to 18",
        "F2 for English speakers: units 1 to 20", "F2 for Vietnamese speakers: units 1 to 19"]
    assert list(progress.news("eo", old, new)) == []
    for line, before, after in (("A1 for Vietnamese speakers, units 11 to 20", False, True),
                                ("B1 for English speakers, 36 units in 2 books", False, True),
                                ("F2 for English speakers", False, True), ("F2 for Vietnamese speakers", False, False),
                                ("The plan of the story and the words of B2", False, True),
                                ("Each book has sound for its dialogues and its stories", False, False)):
        assert (old.true("la", line), new.true("la", line)) == (before, after), line


def test_the_issue_gets_ticks_and_one_comment():
    class Hub:
        sent = []

        def get(self, path):
            row = {"title": "Latin, all levels", "number": 7, "milestone": {"title": "v0.9.0 First"},
                   "body": "- [x] A1 for English speakers, units 1 to 3\n- [ ] A1 for English speakers, units 4 to 5"}
            return row if path.endswith("/7") else [row]

        def send(self, method, path, **data):
            self.sent.append((method, path, data["body"]))

    text = PLAN.replace('"Show a page"', '"Latin, all levels"').replace('["kind/app"]\n', '["kind/app", "lang/la"]\n')
    plan = p.parse(text.replace("[[milestones]]", '"lang/la" = ["006b75", "Latin"]\n\n[[milestones]]', 1))
    old, new = (progress.Books(f"books/la/en/a1/{n:02}.md" for n in range(1, last)) for last in (5, 6))
    assert progress.progress(plan, Hub(), old, new, "v0.1.2") == 1
    (_, path, body), (_, comments, comment) = Hub.sent
    assert body.count("[x]") == 2 and comments == path + "/comments"
    assert comment == ("Handbook v0.1.2 has new units:\n\n- A1 for English speakers: unit 5\n\n"
                       "Now complete in the checklist:\n\n- A1 for English speakers, units 4 to 5")
    assert progress.progress(plan, Hub(), new, new, "v0.1.3") == 1 and len(Hub.sent) == 4


def test_only_new_books_come_into_the_folder(tmp_path):
    files = {"ko-a1.pdf": b"new", "ko-a1.epub": b"book", "la-a1.pdf": b"same", "books.json": b"{}"}
    assets = [{"name": n, "digest": "sha256:" + hashlib.sha256(b).hexdigest()} for n, b in files.items()]

    class Release:
        def read(self, *args):
            if args[:3] == ("gh", "release", "view"):
                return json.dumps({"assets": assets})
            pathlib.Path(args[-1], args[7]).write_bytes(files[args[7]])
            return ""

    for name, content in (("ko-a1.pdf", b"old"), ("la-a1.pdf", b"same"), ("my.pdf", b"mine")):
        (tmp_path / name).write_bytes(content)
    changed, old = regular.bring(Release(), "someone/project", "v0.1.2", tmp_path)
    assert (changed, old) == (["ko-a1.epub", "ko-a1.pdf"], ["my.pdf"])
    assert (tmp_path / "ko-a1.pdf").read_bytes() == b"new" and (tmp_path / "epub/ko-a1.epub").read_bytes() == b"book"
    assert sorted(x.name for x in tmp_path.iterdir()) == ["epub", "ko-a1.pdf", "la-a1.pdf", "my.pdf"]


def test_a_full_disk_does_not_stop_the_site_and_the_issues(clone, hub, capsys, tmp_path, monkeypatch):
    class Live(Local):
        def do(self, *args):
            print("run:", *args)

    def full(*args):
        raise OSError("No space left on device")

    monkeypatch.setattr(regular, "release", lambda *args: None)
    monkeypatch.setattr(regular, "books", lambda *args: None)
    monkeypatch.setattr(regular, "progress", lambda *args: 2)
    monkeypatch.setattr(regular, "bring", full)
    shell = Live(clone)
    shell.go = True
    assert regular.one_round(shell, hub, p.parse(PLAN), "v0.9.0", tmp_path, 1, 1)
    out, err = capsys.readouterr()
    assert "run: gh workflow run refresh.yml" in out and "2 issues of languages changed" in out
    assert "are not all in" in err and "No space left" in err


def test_the_version_goes_into_the_files(tmp_path):
    (tmp_path / "prog").mkdir()
    (tmp_path / "prog/__init__.py").write_text('"""Text."""\n\n__version__ = "0.1.9"\n', encoding="utf-8")
    (tmp_path / "package.json").write_text('{\n  "name": "x",\n  "version": "0.1.9",\n  "a": {"version": "3"}\n}\n',
                                           encoding="utf-8")
    lock = ('{\n  "name": "x",\n  "version": "0.1.9",\n  "packages": {\n    "": {\n      "name": "x",\n'
            '      "version": "0.1.9"\n    },\n    "node_modules/y": {\n      "version": "0.1.9"\n    }\n  }\n}\n')
    (tmp_path / "package-lock.json").write_text(lock, encoding="utf-8")
    assert release.set_version(tmp_path, "0.1.10") == ["__init__.py", "package.json", "package-lock.json"]
    assert '__version__ = "0.1.10"' in (tmp_path / "prog/__init__.py").read_text(encoding="utf-8")
    assert (tmp_path / "package-lock.json").read_text(encoding="utf-8") == lock.replace("0.1.9", "0.1.10", 2)
    assert '"a": {"version": "3"}' in (tmp_path / "package.json").read_text(encoding="utf-8")


def test_the_text_for_a_unit(tmp_path):
    root = pathlib.Path(shutil.copytree(ROOT / "tests/courses", tmp_path / "courses"))
    text = unit_text.text(Courses(root), "vi", "a1-u03", unsure=["One word has no source."])
    assert not list(pr.text_faults(text))
    assert "`lhb join vi-from-en` makes the unit for English speakers" in text and "- One word has no source." in text
    assert " 4 words, 1 pattern, 2 sentences," in text
    with pytest.raises(ValueError, match="does not exist"):
        unit_text.text(Courses(root), "vi", "a1-u99")


def test_the_table_of_the_books_comes_from_the_handbook(tmp_path):
    readme = tmp_path / "README.md"
    readme.write_text("old\n", encoding="utf-8")
    me = ("-c", "user.name=a", "-c", "user.email=a@example.org", "-c", "commit.gpgsign=false")
    for command in (("init", "-q"), ("add", "."), (*me, "commit", "-q", "-m", "x")):
        update_branch.git(tmp_path, *command)
    assert not update_branch.book_links(tmp_path)
    script = tmp_path / "scripts/books_table.py"
    script.parent.mkdir()
    script.write_text(f"import pathlib\npathlib.Path({str(readme)!r}).write_text('new\\n')\n", encoding="utf-8")
    assert update_branch.book_links(tmp_path)
    assert readme.read_text(encoding="utf-8") == "new\n"
    script.write_text("raise SystemExit('no table')\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="no table"):
        update_branch.book_links(tmp_path)
