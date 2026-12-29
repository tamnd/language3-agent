"""Compare texts by the rules of a language. The rules are data in language.yaml, and this file names no language."""

import unicodedata

APOSTROPHES = str.maketrans({"\u2019": "'", "\u2018": "'", "\u02bc": "'"})


def code_point(name):
    """The character of a name as "U+0301"."""
    return chr(int(name[2:], 16))


def without_punctuation(text, keep, gap):
    """Put `gap` in the place of each punctuation mark that is not in `keep`."""
    return "".join(gap if unicodedata.category(c)[0] == "P" and c not in keep else c for c in text)


class Rules:
    """The rules of one language."""

    def __init__(self, data):
        self.data = data
        self.gap = "" if data["spaces"] == "none" else " "
        self.keep = data.get("joined_by", "")
        same = data.get("same", {})
        self.same_letters = same.get("letters", {})
        self.same_words = same.get("words", {})
        marks = data.get("marks", {})
        self.marks = {code_point(m) for names in marks.values() for m in names}
        self.tone = {code_point(m) for m in marks.get("tone", [])}
        letters = data["letters"]
        self.chars = set(letters.get("chars", ""))
        self.blocks = tuple(letters.get("blocks", ()))

    def normal(self, text):
        """The form of a text in which two equal answers are the same string."""
        text = unicodedata.normalize(self.data["fold"], text).translate(APOSTROPHES)
        if self.data["case"] == "ignore":
            text = text.lower()
        text = without_punctuation(text, self.keep, self.gap)
        for old, new in self.same_letters.items():
            text = text.replace(old, new)
        words = text.split()
        if self.same_words:
            words = [self.same_words.get(w, w) for w in words]
        return self.gap.join(words)

    def bare(self, text):
        """Only the letters and the numbers. It compares a sentence with the list of its words."""
        text = unicodedata.normalize(self.data["fold"], text).translate(APOSTROPHES).lower()
        return "".join(without_punctuation(text, "", "").split())

    def strange(self, text):
        """The letters of a text that the language does not use."""
        found = []
        for c in unicodedata.normalize("NFC", text):
            if unicodedata.category(c)[0] not in "LM":
                continue
            parts = unicodedata.normalize("NFD", c.lower())
            plain = unicodedata.normalize("NFC", "".join(p for p in parts if p not in self.tone))
            if not plain or all(p in self.chars or p in self.marks for p in plain):
                continue
            if self.blocks and unicodedata.name(c, "").startswith(self.blocks):
                continue
            found.append(c)
        return found
