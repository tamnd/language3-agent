"""The tools of tools/preview: the commands for the host, and a sync on this computer."""

import argparse
import pathlib
import subprocess
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / "tools/preview"))

import preview  # noqa: E402
import remote  # noqa: E402
from host import Host  # noqa: E402


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    return tmp_path


def test_the_environment_names_the_host(monkeypatch):
    for name in ("", "_FOLDER", "_PATH"):
        monkeypatch.delenv(f"LANGUAGE3_HOST{name}", raising=False)
    assert Host.from_environment().command("a", "true")[:2] == ["bash", "-c"]
    monkeypatch.setenv("LANGUAGE3_HOST", "me@build.example")
    monkeypatch.setenv("LANGUAGE3_HOST_FOLDER", "work here")
    host = Host.from_environment()
    assert host.command("a", "true")[:4] == ["ssh", "-o", "BatchMode=yes", "me@build.example"]
    assert host.address("x") == "me@build.example:work here/x"
    with pytest.raises(ValueError):
        Host("-oProxyCommand=true")


def test_a_script_runs_in_its_folder_with_the_new_path(home):
    host = Host("", "my work", ".local/bin:/opt/x y")
    out = subprocess.run(host.command("a b", 'pwd; echo "$PATH"'), check=True, capture_output=True, text=True).stdout
    folder, path = out.splitlines()
    assert pathlib.Path(folder).resolve() == (home / "my work/a b").resolve()
    assert path.startswith(f"{home}/.local/bin:/opt/x y:")
    assert host.run("a b", "false\ntrue") != 0


def test_a_sync_keeps_what_the_host_made(home):
    tree = home / "tree"
    for name in ("lesson.md", "build/x", "sub/build/y", ".git"):
        (tree / name).parent.mkdir(parents=True, exist_ok=True)
        (tree / name).write_text(name, encoding="utf-8")
    host = Host("", "work")
    host.run("a", "mkdir build && touch old.md build/made.txt")
    host.send(tree, "a")
    there = home / "work/a"
    assert sorted(str(p.relative_to(there)) for p in there.rglob("*") if p.is_file()) == [
        "build/made.txt", "lesson.md", "sub/build/y"]
    host.fetch("a/build", home / "back")
    assert (home / "back/made.txt").exists()


def test_the_design_can_come_from_another_worktree(home):
    lessons, press = home / "lessons", home / "press"
    for path in (lessons / "books/vi/en/01.md", lessons / "press/old.py", lessons / "pictures/vi/a.svg",
                 press / "books/vi/en/02.md", press / "books/ko/en/01.md", press / "press/new.py"):
        path.parent.mkdir(parents=True)
        path.write_text(path.name, encoding="utf-8")
    host = Host("", "work")
    for _ in range(2):
        host.run("p", "true")
        preview.send(host, "p", lessons, "books/vi/en", press)
        there = home / "work/p"
        assert sorted(str(p.relative_to(there)) for p in there.rglob("*") if p.is_file()) == [
            "books/ko/en/01.md", "books/vi/en/01.md", "pictures/vi/a.svg", "press/new.py"]


def test_the_name_of_a_book(tmp_path):
    (tmp_path / "book.yaml").write_text("title: name\nname: vi-from-en \npeople:\n  - name: Lan\n", encoding="utf-8")
    assert preview.book_name(tmp_path) == "vi-from-en"
    for bad in ("title: x\n", "name: ../x\n", "name: $(x)\n"):
        (tmp_path / "book.yaml").write_text(bad, encoding="utf-8")
        with pytest.raises(ValueError):
            preview.book_name(tmp_path)


def test_pages():
    assert preview.pages("4") == (4, 4) and preview.pages("4-9") == (4, 9)
    for bad in ("0", "9-4", "a", "4-", ""):
        with pytest.raises(argparse.ArgumentTypeError):
            preview.pages(bad)


def test_the_script_of_a_preview():
    text = preview.script("books/vi/en", "vi-from-en", (4, 9), 110)
    assert "python -m press.check books/vi/en || faults=3" in text and "scripts/epubcheck.sh" in text
    assert "pdftoppm -r 110 -f 4 -l 9 -png dist/vi-from-en.pdf png/p" in text
    text = preview.script("books/vi/en", "vi-from-en", epub=False)
    assert "--no-epub" in text and "epubcheck" not in text and " -f " not in text


@pytest.mark.parametrize("address", ["git@github.com:a/b.git", "ssh://git@github.com/a/b.git", "https://github.com/a/b"])
def test_the_clone_on_the_host_needs_no_key(address):
    assert remote.public(address) == "https://github.com/a/b.git"
    assert remote.public("../other") == "../other"


def test_a_command_runs_with_the_files_of_the_worktree(home, monkeypatch):
    monkeypatch.setenv("LANGUAGE3_HOST", "")
    monkeypatch.setenv("LANGUAGE3_HOST_FOLDER", "there")
    setup = ["-c", "user.name=x", "-c", "user.email=x@example.invalid", "-c", "commit.gpgsign=false"]
    first = home / "first"
    first.mkdir()
    (first / "a.txt").write_text("old", encoding="utf-8")
    for args in (["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-q", "-m", "Start"]):
        subprocess.run(["git", *setup, *args], cwd=first, check=True)
    subprocess.run(["git", "clone", "-q", str(first), str(home / "tree")], check=True)
    (home / "tree/a.txt").write_text("new", encoding="utf-8")
    command = "mkdir -p dist && git log --format=%s >dist/log && cat a.txt >dist/a"
    for _ in range(2):
        assert remote.main([str(home / "tree"), command, "--fetch", "dist"]) == 0
        assert (home / "tree/dist/log").read_text() == "Start\n" and (home / "tree/dist/a").read_text() == "new"
    assert remote.main([str(home / "tree"), "exit 7"]) == 7
