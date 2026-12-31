"""Tests of tools/strokes. They need no network."""

import json
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "tools/strokes"))
import strokes  # noqa: E402
import tengwar  # noqa: E402


def test_points_of_a_path():
    p = strokes.points("M0,0L100,0", 10)
    assert len(p) == 11 and p[0] == (0, 0) and p[-1] == (100, 0)
    assert strokes.points("M0,0Q50,100 100,0")[-1] == pytest.approx((100, 0))


def test_a_smooth_line_keeps_its_points():
    line = [(0, 0), (50, 40), (100, 0)]
    out = strokes.smooth(line)
    assert out[0] == line[0] and out[-1] == pytest.approx(line[-1])
    assert any(q == pytest.approx(line[1]) for q in out)


def test_a_broad_pen_is_thick_in_one_way_and_thin_in_the_other():
    down = strokes.pen(strokes.points("M0,0L100,100")).area
    up = strokes.pen(strokes.points("M0,0L100,-100")).area
    assert down > 3 * up


def test_pieces_of_one_stroke_come_together():
    end = [[1, 1], [2, 2], [3, 3], [4, 4]]
    out = strokes.pieces(["a", "b", "c"], [[[0, 0], *end], [[9, 9], *end], [[0, 0], [5, 5]]])
    assert [shapes for shapes, _ in out] == [["a", "b"], ["c"]]
    assert out[0][1][0] == [0, 0]


def test_outlines_turn_the_square():
    square = "M 0 900 L 512 900 L 512 388 L 0 388 Z"
    made = strokes.outlines([([square], [[0, 900], [256, 600], [512, 388]])])[0]
    assert made["shape"] == "M0 0L500 0L500 500L0 500Z"
    assert made["line"][0] == [0, 0] and made["line"][-1] == [500, 500]


def test_all_tengwar():
    made = strokes.letters()
    assert set(made["letters"]) == set(tengwar.LETTERS) and set(made["marks"]) == set(tengwar.MARKS)
    assert len(made["letters"]) >= 34
    count = {name: len(x["strokes"]) for name, x in made["letters"].items()}
    assert (count["tinco"], count["ando"], count["malta"]) == (2, 3, 4)
    for x in made["letters"].values():
        assert x["left"] < x["right"] and all(s["shape"].endswith("Z") for s in x["strokes"])


def test_signs_of_the_lessons(tmp_path):
    lesson = "::: signs A\n名 | míng | name | help | 名字 = name\n:::\n\n"
    lesson += "::: strokes B\n好 | hǎo | good\nword: 你好 | nǐ hǎo\n"
    lesson += "hand: 谢 | xiè\n:::\n\n茶\n"
    for name in ("books/zh/en/a1/01.md", "books/vi/en/01.md", "books/zh/story.md"):
        file = tmp_path / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(lesson, encoding="utf-8")
    assert strokes.wanted(tmp_path / "books") == {"zh": set("名字你好"), "ja": set()}


def test_a_wrong_hash_stops_the_tool(tmp_path):
    (tmp_path / "graphics.txt").write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit, match="sha256"):
        strokes.fetch("hanzi", tmp_path)


def test_the_two_sources_must_agree(tmp_path, monkeypatch):
    row = {"character": "一", "strokes": ["M 0 900 L 512 900 L 512 388 Z"], "medians": [[[0, 800], [500, 800]]]}
    two = row | {"strokes": row["strokes"] * 2, "medians": [[[0, 800], [500, 800]], [[0, 300], [500, 300]]]}
    data = {"hanzi": row, "simplified": row}
    monkeypatch.setattr(strokes, "fetch", lambda name, cache: json.dumps(data[name]).encode())
    assert len(strokes.signs_of("zh", {"一"}, tmp_path)["一"]) == 1
    data["simplified"] = two
    with pytest.raises(SystemExit, match="same number"):
        strokes.signs_of("zh", {"一"}, tmp_path)
    with pytest.raises(SystemExit, match="no data"):
        strokes.signs_of("zh", {"一", "二"}, tmp_path)
