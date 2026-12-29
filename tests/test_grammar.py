import pytest

from lhb.grammar import GrammarError, expand, read, split


@pytest.mark.parametrize(("text", "answers"), [
    ("tea", ["tea"]),
    ("(a | b) c", ["a c", "b c"]),
    ("[a] b", ["a b", "b"]),
    ("[a | b] c", ["a c", "b c", "c"]),
    ("coffee[s]", ["coffees", "coffee"]),
    ("a [b (c | d)] e", ["a b c e", "a b d e", "a e"]),
    ("{who} go", ["I go", "we go"]),
    ("a | b", ["a", "b"]),
    ("[a] [a]", ["a a", "a", ""]),
])
def test_expand(text, answers):
    assert expand(text, {"who": ["I", "we"]}) == answers


@pytest.mark.parametrize(("text", "message"), [
    ("(a", "`(` has no partner"),
    ("a)", "`)` has no partner"),
    ("[a)", "`[` has no partner"),
    ("{x} a", "no shared set `x`"),
    ("a {b", "no shared set|partner"),
    ("(a|b)" * 13, "more than 5000"),
])
def test_errors(text, message):
    with pytest.raises(GrammarError, match=message.replace("(", r"\(").replace(")", r"\)").replace("[", r"\[")):
        expand(text)


def test_line():
    assert split("~ a b :: x") == ("noted", "a b", "x")
    assert split("! a :: x") == ("mistake", "a", "x")
    assert split("a") == ("right", "a", None)
    with pytest.raises(GrammarError, match="no note"):
        split("a ::")


def test_the_lines_together_have_a_limit():
    with pytest.raises(GrammarError, match="together"):
        read(["(a|b)" * 12, "(c|d)" * 12])
