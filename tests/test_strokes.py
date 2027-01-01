"""Tests of tools/strokes. They need no network."""

import json
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "tools/strokes"))
import devanagari  # noqa: E402
import hangul  # noqa: E402
import order  # noqa: E402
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
    data = {"hanzi": json.dumps(row), "simplified": json.dumps(row), "kinds": "U+4E00\t一\t1"}
    monkeypatch.setattr(strokes, "fetch", lambda name, cache: data[name].encode())
    assert len(strokes.signs_of("zh", {"一"}, tmp_path)["一"]) == 1
    data["kinds"] = "U+4E00\t一\t2"
    with pytest.raises(SystemExit, match="another order"):
        strokes.signs_of("zh", {"一"}, tmp_path)
    data["simplified"] = json.dumps(two)
    with pytest.raises(SystemExit, match="same number"):
        strokes.signs_of("zh", {"一"}, tmp_path)
    with pytest.raises(SystemExit, match="no data"):
        strokes.signs_of("zh", {"一", "二"}, tmp_path)


def test_all_letters_of_hangul():
    made = strokes.jamo()
    assert set(made) == set(hangul.LETTERS) == {chr(c) for c in range(0x3131, 0x3164)} - set("ㄳㄵㄶㄺㄻㄼㄽㄾㄿㅀㅄ")
    count = "".join(str(len(made[x])) for x in "ㄱㄴㄷㄹㅁㅂㅅㅇㅈㅊㅋㅌㅍㅎ")
    assert count == "11233421232343"
    assert [len(made[x]) for x in "ㅏㅑㅓㅕㅗㅛㅜㅠㅡㅣ"] == [2, 3, 2, 3, 2, 3, 2, 3, 1, 1]
    assert len(made["ㅃ"]) == 2 * len(made["ㅂ"]) and len(made["ㅞ"]) == len(made["ㅜ"]) + len(made["ㅔ"])


def test_the_letters_of_hindi():
    made = strokes.aksharas()
    assert set(made) == set(devanagari.LETTERS) | set(devanagari.SIGNS)
    assert set("कखगघचछजझटठडढणतथदधनपफबभमयरलवशषसह") <= set(made)
    assert [len(made[x]) for x in "नमतरह"] == [3, 3, 3, 2, 3]
    assert [len(made[x]["strokes"]) for x in "ाीुेोि"] == [2, 3, 2, 2, 3, 5]
    for name, x in made.items():
        lines = [s["line"] for s in (x["strokes"] if name in devanagari.SIGNS else x)]
        start, *_, end = lines[-1]      # the line on top
        assert start[1] == end[1] == devanagari.TOP and start[0] < end[0], name
        assert all(0 <= n <= 1000 for line in lines for p in line for n in p)
    assert made["ि"]["under"] == [] and len(made["ा"]["under"]) == len(devanagari.NA)


def test_a_brush_can_have_a_thin_end():
    line = [(0, 0), (400, 0)]
    assert strokes.brush(line, thin_end=True).area < 0.85 * strokes.brush(line).area


def test_a_curve_of_kanjivg():
    line = order.curve("M10,20c0,0 10,0 10,0s10,0 10,10")
    assert line[0] == (10, 20) and line[12] == pytest.approx((20, 20)) and line[-1] == pytest.approx((30, 30))


def test_the_order_of_two_lists_of_lines():
    cross = [[(0, 50), (100, 50)], [(50, 0), (50, 100)]]
    assert order.differences(cross, [[(0, 5), (10, 5)], [(5, 0), (5, 10)]]) == []
    assert order.differences(cross, cross[::-1]) == ["order of 1 and 2"]
    assert order.differences(cross, [cross[0], cross[1][::-1]]) == ["direction of 2"]


def test_the_kinds_of_strokes():
    lines = [[(100, 500), (900, 480)], [(500, 100), (500, 900)], [(500, 100), (100, 800)], [(500, 100), (900, 800)]]
    assert [order.kinds(line) for line in lines] == [{"1"}, {"2"}, {"3"}, {"4"}]
    assert "5" in order.kinds([(100, 100), (800, 100), (800, 900)])
    assert order.same(lines, ["1234"]) and not order.same(lines, ["2134"]) and not order.same(lines, ["123"])


def test_the_sequences_of_a_sign():
    assert order.sequences("3121(534|543)") == ["3121534", "3121543"]
    assert set(order.sequences(r"(35|32)\1")) >= {"3535", "3232"}
    assert order.conway("# text\nU+4E00\t一\t1\nU+4E8C!\t二*\t11\n") == {"一": ["1"], "二": ["11"]}
