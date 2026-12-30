"""The scripts of tools/voice that need no model and no network."""

import io
import json
import pathlib
import sys
import tarfile
import urllib.error

import pytest
import yaml

ROOT = pathlib.Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "tools/voice"))

import copy_engine  # noqa: E402
import recogniser_rates  # noqa: E402
import replay_recogniser  # noqa: E402
import sample_clips  # noqa: E402

COURSES = str(ROOT / "tests/courses")


def jsonl(*rows):
    return "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)


def test_the_copy_engine_takes_a_clip_by_its_name(tmp_path, monkeypatch):
    clips, out = tmp_path / "clips", tmp_path / "out"
    clips.mkdir()
    out.mkdir()
    (clips / "a.wav").write_bytes(b"sound")
    monkeypatch.setattr("sys.stdin", io.StringIO(jsonl({"out": f"{out}/a.wav"}, {"out": f"{out}/b.wav"})))
    copy_engine.main([str(clips)])
    assert [(p.name, p.read_bytes()) for p in out.iterdir()] == [("a.wav", b"sound")]


def test_the_replay_gives_the_new_path_and_the_old_answer(tmp_path, monkeypatch, capsys):
    old = tmp_path / "heard.jsonl"
    old.write_text(jsonl({"file": "there/a.wav", "text": "Chào.", "engine": "ear@1"}), encoding="utf-8")
    monkeypatch.setattr("sys.stdin", io.StringIO(jsonl({"file": "here/a.wav"}, {"file": "here/b.wav"})))
    replay_recogniser.main([str(old)])
    out = [json.loads(x) for x in capsys.readouterr().out.splitlines()]
    assert out == [{"file": "here/a.wav", "text": "Chào.", "engine": "ear@1"}]


def test_the_rates_of_two_files(tmp_path, capsys):
    clips, heard = tmp_path / "clips.jsonl", tmp_path / "heard.jsonl"
    clips.write_text(jsonl({"file": "1", "lang": "vi", "text": "Cho em trà."},
                           {"file": "2", "lang": "vi", "text": "Cảm ơn em."},
                           {"file": "3", "lang": "vi", "text": "No answer."}), encoding="utf-8")
    heard.write_text(jsonl({"file": "1", "text": "cho em trà"}, {"file": "2", "text": "Xin"}), encoding="utf-8")
    ask = ["--courses", COURSES, "--clips", str(clips)]
    assert recogniser_rates.main([*ask, "--heard", str(heard)]) == 0
    out = capsys.readouterr().out
    assert "vi, sentence: 2 clips" in out and "0.20: 1  0.25: 1" in out and "of 2\n" in out
    assert "Cảm ơn em. -> Xin (7 letters)" in out and "Cho em trà. ->" not in out
    with pytest.raises(SystemExit):
        recogniser_rates.main(ask)
    heard.write_text("", encoding="utf-8")
    assert recogniser_rates.main([*ask, "--heard", str(heard)]) == 1
    assert "no recogniser heard a clip" in capsys.readouterr().err


def test_the_rates_of_the_records(tmp_path, capsys):
    folder = tmp_path / "vi/a1-u03"
    folder.mkdir(parents=True)
    row = {"lang": "vi", "variety": None, "voice": "s-f1", "kind": "synthetic", "engine": "test@1", "checks": {},
           "licence": "CC-BY-4.0", "made": "2026-01-01", "sha256": "0" * 64, "recogniser": "ear@1", "listener": None}
    (folder / "records.yaml").write_text(yaml.safe_dump([
        {**row, "id": "vi.w.tra-s-f1", "text": "trà", "heard": None},
        {**row, "id": "vi-a1-u03-s01-s-f1", "text": "Cho em trà.", "heard": "Cho em cà phê."}]), encoding="utf-8")
    assert recogniser_rates.main(["--courses", COURSES, str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "vi, sentence: 1 clips" in out and "vi, word" not in out and "a wrong text" not in out
    assert recogniser_rates.main(["--courses", COURSES, str(ROOT / "briefs")]) == 1


@pytest.mark.parametrize(("title", "text"), [
    ("File:LL-Q9199 (vie)-Someone-nước.wav", "nước"),
    ("File:LL-Q1860 (eng)-Someone-well-known.wav", "well-known"),
    ("File:LL-Q1860 (eng)-Someone.wav", ""), ("File:other.ogg", "")])
def test_the_word_in_a_title(title, text):
    assert sample_clips.word(title) == text


def test_a_sample_is_from_the_whole_list():
    assert sample_clips.spread(list(range(10)), 3) == [0, 3, 6]
    assert sample_clips.spread([1, 2], 5) == [1, 2]


def test_a_sample_without_a_network(tmp_path, monkeypatch, capsys):
    """An archive with a path that leaves the folder gives a file with a number, and a word keeps its credit."""
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive, mode="w:gz") as t:
        for name in ("../../bad.wav", "dev/unknown.wav", "dev/2.wav", "dev/3.wav"):
            info = tarfile.TarInfo(name)
            info.size = 4
            t.addfile(info, io.BytesIO(b"RIFF"))
    page = {"title": "File:LL-Q1 (vie)-Someone-nước.wav", "imageinfo": [{
        "size": 4, "url": "https://example.org/clip", "descriptionurl": "https://example.org/page",
        "extmetadata": {"LicenseShortName": {"value": "CC0"}, "Artist": {"value": '<a href="x">Someone</a>'}}}]}
    answers = {"dev.tsv": b"1\tbad.wav\tMot\n2\t2.wav\tHai\n3\t3.wav\tBa\n", "dev.tar.gz": archive.getvalue(),
               "api.php": json.dumps({"query": {"pages": {"7": page}}}).encode(), "clip": b"RIFF"}
    monkeypatch.setattr(sample_clips, "get", lambda url: io.BytesIO(
        answers[url.partition("?")[0].rpartition("/")[2]]))
    monkeypatch.setattr(sample_clips.time, "sleep", lambda s: None)
    out = tmp_path / "a/sample"
    assert sample_clips.main([str(out), "--language", "vi", "--count", "2"]) == 0
    rows = [json.loads(x) for x in (out / "clips.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [(r["kind"], r["text"], r["licence"]) for r in rows] == [
        ("sentence", "Mot", "CC BY 4.0"), ("sentence", "Hai", "CC BY 4.0"), ("word", "nước", "CC0")]
    assert rows[2]["by"] == "Someone" and rows[2]["source"] == "https://example.org/page"
    assert sorted(p.name for p in tmp_path.rglob("*.wav")) == ["sentence-000.wav", "sentence-001.wav", "word-000.wav"]
    assert "vi: 2 sentences\nvi: 1 words" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        sample_clips.main([str(out)])


def test_a_busy_server_gets_one_more_request_and_no_other_language(tmp_path, monkeypatch, capsys):
    asked, waits = [], []

    def busy(url):
        asked.append(url)
        raise urllib.error.HTTPError(url, 429, "Too many requests", {"Retry-After": "90"}, None)

    monkeypatch.setattr(sample_clips, "get", busy)
    monkeypatch.setattr(sample_clips.time, "sleep", waits.append)
    assert sample_clips.main([str(tmp_path / "sample"), "--language", "eo", "--language", "la"]) == 1
    assert (len(asked), waits) == (2, [90])
    assert "eo: words: the server wants no more requests now" in capsys.readouterr().err
