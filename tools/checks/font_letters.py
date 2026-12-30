#!/usr/bin/env python3
"""Name the letters of our languages that a font file does not have. It needs the package fonttools."""

import argparse
import pathlib
import sys
import unicodedata

SETS = {
    "vi": "ăâđêôơưạảấầẩẫậắằẳẵặẹẻẽếềểễệỉĩịọỏốồổỗộớờởỡợụủũứừửữựỳỵỷỹáàãéèíìóòõúùý",
    "pinyin": "āáǎàēéěèīíǐìōóǒòūúǔùǖǘǚǜüńňǹ",
    "eo": "ĉĝĥĵŝŭ",
    "la": "āēīōūȳ",
    "sjn": "âêîôûŷáéíóúýëðþ",
    "ipa": "ˈˌːəɪʊŋθðʃʒɹɚɝæɑɔɛʌɡɾʔɲʈ",
}
# These letters have no capital letter in the text of a book.
SMALL_ONLY = ("ipa",)


def wanted(names, text=""):
    """{name: its letters}, with the capital letters, and the letters of a text."""
    out = {n: set(SETS[n]) | (set() if n in SMALL_ONLY else set(SETS[n].upper())) for n in names}
    if text:
        out["text"] = {c for c in unicodedata.normalize("NFC", text) if not c.isspace() and c.isprintable()}
    return out


def missing(has, letters):
    """{name: the letters that are not there}, only where something is missing."""
    found = {name: "".join(sorted(c for c in chars if ord(c) not in has)) for name, chars in letters.items()}
    return {name: chars for name, chars in found.items() if chars}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("font", nargs="+", type=pathlib.Path, help="a TTF, OTF, WOFF or TTC file")
    ap.add_argument("--for", dest="names", action="append", choices=SETS, help="only this set (all sets)")
    ap.add_argument("--text", type=pathlib.Path, help="also each letter of this file")
    a = ap.parse_args(argv)
    from fontTools.ttLib import TTFont

    text = a.text.read_text(encoding="utf-8") if a.text else ""
    letters, status = wanted(a.names or SETS, text), 0
    for path in a.font:
        # A TTC file has more fonts, and the first one has the same letters as the others in nearly all files.
        with TTFont(path, fontNumber=0, lazy=True) as font:
            found = missing(font.getBestCmap() or {}, letters)
        print(f"{path}: " + ("; ".join(f"{n}: {chars}" for n, chars in found.items()) or "all letters"))
        status |= bool(found)
    return status


if __name__ == "__main__":
    sys.exit(main())
