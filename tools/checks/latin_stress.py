#!/usr/bin/env python3
"""Find the strong syllable of a Latin word, or check the words that stand divided in a chapter.

The rule: a word of two syllables is strong on the first one. In a longer word the syllable before the last is strong
when it is heavy, and if not, the one before it. The long vowels need their marks.
"""

import argparse
import pathlib
import re
import sys
import unicodedata

LONG, SHORT = "āēīōūȳ", "aeiouyăĕĭŏŭëï"
VOWELS = LONG + SHORT
PAIRS = ("ae", "au", "oe")
SPAN = re.compile(r'<span lang="la">([^<]*)</span>')
JOINED = ("que", "ne", "ve")      # small words that join the end of another word


def sounds(word):
    """The sounds of a word as (is it a vowel, letters)."""
    w, out, i = unicodedata.normalize("NFC", word).lower(), [], 0
    while i < len(w):
        after = w[i + 1:i + 2]
        two = w[i:i + 2]
        if two in PAIRS:
            out.append((True, two))
        elif two == "qu" or two in ("ch", "ph", "th", "rh"):
            out.append((False, two))
        elif two == "gu" and w[i - 1:i] == "n" and w[i + 2:i + 3] in tuple(VOWELS):
            out.append((False, two))
        elif w[i] == "i" and after and after in "aeouāēōū" and (not out or out[-1][0] and out[-1][1] not in LONG):
            out.append((False, "i"))
        else:
            out.append((w[i] in VOWELS, w[i]))
        i += len(out[-1][1])
    return out


def syllables(word):
    """The syllables of a word as (letters, is it heavy)."""
    s = sounds(word)
    vowels = [i for i, (vowel, _) in enumerate(s) if vowel]
    if not vowels:
        raise ValueError(f"{word} has no vowel")
    out, start = [], 0
    for a, b in zip(vowels, [*vowels[1:], None], strict=True):
        between = [x for _, x in s[a + 1:b]]
        if b is None:
            cut = len(s)
        else:
            goes = min(len(between), 1)
            # A group such as `tr` or `pl` starts the next syllable.
            if len(between) > 1 and between[-1] in ("l", "r") and between[-2] in ("p", "b", "t", "d", "c", "g", "f",
                                                                                  "ch", "ph", "th"):
                goes = 2
            cut = b - goes
        heavy = s[a][1] in PAIRS or s[a][1] in LONG or cut > a + 1
        # `x` and `z` are two consonants, and `i` between two vowels is a long one.
        heavy = heavy or (b is not None and len(between) == 1 and between[0] in ("x", "z", "i", "j"))
        out.append(("".join(x for _, x in s[start:cut]), heavy))
        start = cut
    return out


def strong(word):
    """The number of the strong syllable, from 0."""
    s = syllables(word)
    return max(len(s) - 2, 0) if len(s) < 3 or s[-2][1] else len(s) - 3


def show(word):
    n = strong(word)
    return "-".join(x.upper() if i == n else x for i, (x, _) in enumerate(syllables(word)))


def wrong(text):
    """(what stands there, what is right) for each word of a chapter that is divided in another way."""
    for shown in SPAN.findall(text):
        plain = shown.replace("**", "")
        if not re.fullmatch(r"[^\W\d_]+(?:-[^\W\d_]+)+", plain):
            continue
        right = show(plain.replace("-", ""))
        if "**" not in shown:
            if plain.lower() != right.lower():
                yield shown, right.lower()
            continue
        parts = shown.split("-")
        marked = [i for i, x in enumerate(parts) if x.startswith("**") and x.endswith("**")]
        same = plain.lower() == right.lower() and marked == [strong(plain.replace("-", ""))]
        # With -que the syllable before it is strong, and a program cannot know if `que` is this word.
        joined = parts[-1].lower() in JOINED and marked == [len(parts) - 2]
        if not same and not joined:
            yield shown, right


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("word", nargs="*", help="words with the marks of the long vowels")
    ap.add_argument("--check", nargs="+", type=pathlib.Path, metavar="FILE", default=[], help="chapters in Markdown")
    a = ap.parse_args(argv)
    for word in a.word:
        try:
            print(show(word))
        except ValueError as e:
            ap.error(str(e))
    count = 0
    for path in a.check:
        for shown, right in wrong(path.read_text(encoding="utf-8")):
            print(f"{path}: {shown}: the rule gives {right}")
            count += 1
    return 1 if count else 0


if __name__ == "__main__":
    sys.exit(main())
