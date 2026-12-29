"""Facts about writing systems. A new language gets good first values from its script."""

# ISO 15924 code: the beginnings of the Unicode names of its letters.
BLOCKS = {
    "Arab": ["ARABIC"], "Armn": ["ARMENIAN"], "Beng": ["BENGALI"], "Bopo": ["BOPOMOFO"], "Cans": ["CANADIAN SYLLABICS"],
    "Cher": ["CHEROKEE"], "Cyrl": ["CYRILLIC"], "Deva": ["DEVANAGARI"], "Ethi": ["ETHIOPIC"], "Geor": ["GEORGIAN"],
    "Grek": ["GREEK"], "Gujr": ["GUJARATI"], "Guru": ["GURMUKHI"], "Hang": ["HANGUL"], "Hebr": ["HEBREW"],
    "Hans": ["CJK"], "Hant": ["CJK"], "Jpan": ["CJK", "HIRAGANA", "KATAKANA", "IDEOGRAPHIC"], "Khmr": ["KHMER"],
    "Knda": ["KANNADA"], "Kore": ["HANGUL", "CJK"], "Laoo": ["LAO"], "Latn": ["LATIN"], "Mlym": ["MALAYALAM"],
    "Mong": ["MONGOLIAN"], "Mymr": ["MYANMAR"], "Nkoo": ["NKO"], "Orya": ["ORIYA"], "Sinh": ["SINHALA"],
    "Taml": ["TAMIL"], "Telu": ["TELUGU"], "Tfng": ["TIFINAGH"], "Thaa": ["THAANA"], "Thai": ["THAI"],
    "Tibt": ["TIBETAN"], "Vaii": ["VAI"], "Yiii": ["YI SYLLABLE"],
}
RIGHT_TO_LEFT = {"Arab", "Hebr", "Nkoo", "Thaa"}
NO_SPACES = {"Hans", "Hant", "Jpan", "Khmr", "Laoo", "Mymr", "Thai", "Tibt"}
NO_CASE = set(BLOCKS) - {"Armn", "Cher", "Cyrl", "Grek", "Latn"}


def first_values(script):
    """The first values of a language with this script. A person can change each of them."""
    return {
        "direction": "rtl" if script in RIGHT_TO_LEFT else "ltr",
        "spaces": "none" if script in NO_SPACES else "words",
        "blocks": BLOCKS.get(script),
        "case": "count" if script in NO_CASE else "ignore",
        "typo_from": 0 if script in NO_SPACES else 5,
        "fold": "NFKC" if script in {"Hans", "Hant", "Jpan"} else "NFC",
    }
