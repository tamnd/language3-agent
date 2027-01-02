"""update_branch, wave_issues, series_issues and language_index, with small repositories and plans and no network."""

import pathlib
import subprocess
import sys
import tomllib

import pytest

ROOT = pathlib.Path(__file__).parents[1]
sys.path[:0] = [str(ROOT / "tools/project"), str(ROOT / "tools/catalogue")]

import language_index  # noqa: E402
import series_issues  # noqa: E402
import update_branch as u  # noqa: E402
import wave_issues  # noqa: E402

ROW = "| [A1](https://example.org/releases/latest/download/xx-from-en-a1.pdf) |\n"
LINK = "# Books\n\n| Course |\n| --- |\n" + ROW + "\nText\n"


def git(folder, *args):
    who = ("-c", "user.name=T", "-c", "user.email=t@example.org", "-c", "commit.gpgsign=false")
    subprocess.run(("git", "-C", folder, *who, *args), check=True, capture_output=True)


def save(folder, files, text):
    for name, body in files.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "-m", text)


@pytest.fixture
def repo(tmp_path):
    """Main took the first part of the branch as one commit and made a release. The branch went on."""
    git(tmp_path, "init", "-q", "-b", "main")
    for key, value in {"user.name": "T", "user.email": "t@example.org", "commit.gpgsign": "false"}.items():
        git(tmp_path, "config", key, value)
    save(tmp_path, {"plan.md": "old\n", "README.md": "start\n"}, "start")
    git(tmp_path, "checkout", "-q", "-b", "work")
    save(tmp_path, {"plan.md": "part one\n", "changes/one.md": "- Added: one.\n"}, "one")
    git(tmp_path, "checkout", "-q", "main")
    save(tmp_path, {"plan.md": "part one\n", "changes/one.md": "- Added: one.\n"}, "one (#1)")
    git(tmp_path, "rm", "-q", "changes/one.md")
    save(tmp_path, {"README.md": LINK}, "release")
    git(tmp_path, "checkout", "-q", "work")
    save(tmp_path, {"plan.md": "part two\n", "README.md": "other\n", "changes/two.md": "- Added: two.\n"}, "two")
    return tmp_path


def test_branch_keeps_its_own_newer_text(repo):
    assert u.update(repo, fetch=False, main="main") == []
    assert (repo / "plan.md").read_text() == "part two\n"
    assert (repo / "README.md").read_text() == LINK
    assert [p.name for p in (repo / "changes").iterdir()] == ["two.md"]
    assert u.git(repo, "status", "--porcelain") == ""


def test_the_table_of_the_books_comes_from_main(repo):
    git(repo, "checkout", "-q", "main")
    git(repo, "checkout", "-q", "-b", "new")
    save(repo, {"README.md": LINK.replace(ROW, ROW + ROW.replace("a1", "a2")).replace("Text", "New text")}, "new")
    assert u.update(repo, fetch=False, main="main") == []
    assert (repo / "README.md").read_text() == LINK.replace("Text", "New text")
    assert not u.main_table(repo, "main")


def test_real_conflict_stays_for_a_person(repo):
    git(repo, "checkout", "-q", "main")
    save(repo, {"plan.md": "part one, corrected\n"}, "correct")
    git(repo, "checkout", "-q", "work")
    assert u.update(repo, fetch=False, main="main") == ["plan.md"]
    assert u.git(repo, "rev-parse", "-q", "--verify", "MERGE_HEAD")


def test_open_changes_stop_the_merge(repo):
    (repo / "plan.md").write_text("not saved\n")
    with pytest.raises(SystemExit, match="Commit them first"):
        u.update(repo, fetch=False, main="main")


PLAN = """---
code: xx
name: Exish
wave: 1
region: europe
partner: "no"
highest: b1
---
## Levels
| Level | Books |
| --- | --- |
| a1 | 1, 20 units |
| b1 | 2, 36 units |

## Checklist
- [ ] A reader for "Exish"
- [ ] Units 1 to 3
- [ ] Second reading by a teacher
"""


def test_issue_of_a_language_is_valid_toml():
    done = wave_issues.boxes("xx", PLAN, ["English"])
    data = tomllib.loads("[[milestones]]\n" + wave_issues.issue("xx", "Exish", done))["milestones"][0]["issues"][0]
    assert data["labels"][-1] == "lang/xx"
    assert data["done"][:2] == ['A reader for "Exish"', "A1 for English speakers, units 1 to 3"]
    assert "B1 for English speakers, 36 units in 2 books" in data["done"]
    with pytest.raises(SystemExit):
        wave_issues.boxes("xx", "no table", ["English"])


def test_issue_of_a_series_has_a_box_for_each_group(tmp_path):
    table = "| Unit | Title |\n| --- | --- |\n"
    (tmp_path / "xx-a1.md").write_text(f"### At home\n{table}| 1 | A |\n| 2 | B |\n\n### Food\n{table}| 3 | C |\n")
    (tmp_path / "xx-c1-c2.md").write_text(f"### Style\n{table}| 1 | D |\n")
    done = series_issues.boxes(series_issues.plans(tmp_path, "xx"), ["English"])
    assert done[:3] == ["A1: the plan of the 3 units", "A1, units 1 to 2: At home", "A1, units 3 to 3: Food"]
    assert "C1 and C2, units 1 to 1: Style" in done
    data = tomllib.loads("[[milestones]]\n" + series_issues.issue("xx", "Exish", "grammar", done))
    assert data["milestones"][0]["issues"][0]["title"] == "Exish, grammar books"
    with pytest.raises(SystemExit):
        series_issues.boxes([("A1", "no group")], ["English"])


def test_index_has_a_row_for_the_region(tmp_path, capsys):
    (tmp_path / "xx.md").write_text(PLAN)
    (tmp_path / "README.md").write_text("not a plan")
    language_index.main(tmp_path)
    shown = capsys.readouterr()
    assert "[Exish](xx.md) b1" in shown.out
    assert "1 files, 0 partner" in shown.err
