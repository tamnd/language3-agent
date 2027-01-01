"""Spelling to sound for Latin, Esperanto and Sindarin.

Each function takes a text and gives a list of Word. A Word has a list of Phone. The rules follow the sounds in
languages/<code>/sounds.yaml of the courses. Every rule has a test in tests/test_audio_phones.py.
"""

import re
import unicodedata
from dataclasses import dataclass, field


@dataclass
class Phone:
    ipa: str
    vowel: bool = False
    long: bool = False
    stress: bool = False
    glide: bool = False  # the second part of a diphthong


@dataclass
class Word:
    text: str
    phones: list = field(default_factory=list)
    before: str = ""
    after: str = ""

    def ipa(self):
        """The word in IPA, with the stress mark before the syllable."""
        start = stressed_onset(self.phones)
        out = []
        for i, p in enumerate(self.phones):
            if i == start:
                out.append("ˈ")
            out.append(p.ipa + ("ː" if p.long else ""))
        return "".join(out)


def ipa(words):
    return " ".join(w.before + w.ipa() + w.after for w in words)


MARKS = ",.?!;:"


def clean(text):
    """A line as the voice says it, without the marks around it. "nín (my)": the part in brackets is for the reader."""
    return re.sub(r"\s*\([^)]*\)", "", text or "").strip().strip('“”"').strip()


def split(text):
    """Cut a text into words. Keep the marks that make a pause."""
    text = unicodedata.normalize("NFC", text).replace("…", ".")
    text = re.sub(r"\s[-–—]\s", ", ", text)
    out = []
    for piece in text.split():
        m = re.match(r"^([^\w']*)(.*?)([^\w']*)$", piece, re.S)
        core = m.group(2)
        after = "".join(c for c in m.group(3) if c in MARKS)[:1]
        if not core:
            if out and after and not out[-1].after:
                out[-1].after = after
            continue
        out.append(Word(core, after=after))
    return out


# Two consonants that begin a syllable together.
STOPS = set("pbtdkɡfθðxv")
LIQUIDS = set("rlɾ")


def nuclei(phones):
    return [i for i, p in enumerate(phones) if p.vowel]


def stressed_onset(phones):
    """The index of the first phone of the stressed syllable, or -1."""
    at = next((i for i, p in enumerate(phones) if p.stress), -1)
    if at < 0:
        return -1
    i = at
    while i > 0 and not phones[i - 1].vowel and not phones[i - 1].glide:
        i -= 1
    if i == 0:
        return 0
    count = at - i
    if count <= 1:
        return i
    a, b = phones[at - 2], phones[at - 1]
    if b.ipa in ("w", "j") and a.ipa not in ("w", "j"):
        return at - 2
    if a.ipa in STOPS and b.ipa in LIQUIDS and not a.long:
        return at - 2
    if a.ipa == "s" and i < at - 1 and b.ipa in "ptk" and a is not phones[i]:
        return at - 2
    return at - 1


def weigh(phones, k, double, cluster_light):
    """True if the syllable of the nucleus number k is heavy."""
    n = nuclei(phones)
    i = n[k]
    if phones[i].long:
        return True
    j = i + 1
    if j < len(phones) and phones[j].glide:
        return True
    end = n[k + 1] if k + 1 < len(n) else len(phones)
    group = phones[j:end]
    if any(p.long for p in group):
        return True
    count = sum(2 if p.ipa in double else 1 for p in group)
    if count < 2:
        return False
    if len(group) == 2 and group[1].ipa == "w" and group[0].ipa == "k":
        return False  # qu is one consonant
    if cluster_light and len(group) == 2 and group[0].ipa in STOPS and group[1].ipa in LIQUIDS:
        return False
    return True


def stress_heavy(phones, double=(), cluster_light=False):
    """Latin and Sindarin: the last but one syllable if it is heavy, or the one before it."""
    n = nuclei(phones)
    if len(n) < 2:
        return
    if len(n) == 2:
        k = 0
    else:
        k = len(n) - 2 if weigh(phones, len(n) - 2, double, cluster_light) else len(n) - 3
    phones[n[k]].stress = True


def merge_double(phones):
    """Two equal consonants together are one long consonant."""
    out = []
    for p in phones:
        if out and not p.vowel and not p.glide and out[-1].ipa == p.ipa and not out[-1].vowel and not out[-1].glide:
            out[-1].long = True
        else:
            out.append(p)
    return out


# Latin, restored classical.

LA_LONG = dict(zip("āēīōūȳ", "aeiouy", strict=False))
LA_SHORT = {"a": "a", "e": "ɛ", "i": "ɪ", "o": "ɔ", "u": "ʊ", "y": "y"}
LA_VOWELS = set("aeiouy") | set(LA_LONG)
# Words in which eu or ui is one syllable.
LA_EU = ("heus", "heu", "eheu", "seu", "neu", "ceu")
LA_EI = ("ei", "hei")  # the cry of pain; in other words e and i are two syllables
LA_UI = ("cui", "huic", "cuique", "cuidam", "hui")
LA_WEAK = {"et", "cum", "an", "in", "ad", "ex", "ē", "ā", "ab", "dē", "sed", "aut", "ut", "sī", "per"}


def latin_word(text, final_m="m"):
    s = text.lower().replace("æ", "ae").replace("œ", "oe").replace("j", "i")
    s = unicodedata.normalize("NFC", s)
    out = []
    i = 0

    def at(k):
        return s[k] if 0 <= k < len(s) else ""

    while i < len(s):
        c, d = s[i], at(i + 1)
        if c in LA_VOWELS:
            if (
                c == "i"
                and d in LA_VOWELS
                and d
                and (i == 0 or at(i - 1) in LA_VOWELS)
                and at(i - 2) + at(i - 1) != "qu"
            ):
                # A consonant i. Between vowels it is long: maior is mai-jor.
                out.append(Phone("j", long=i > 0))
                i += 1
                continue
            pair = c + d
            if pair == "ae":
                out += [Phone("a", vowel=True), Phone("ɪ", glide=True)]
                i += 2
                continue
            if pair == "oe":
                out += [Phone("ɔ", vowel=True), Phone("ɪ", glide=True)]
                i += 2
                continue
            if pair == "au":
                out += [Phone("a", vowel=True), Phone("ʊ", glide=True)]
                i += 2
                continue
            if pair == "eu" and s.startswith(LA_EU):
                out += [Phone("ɛ", vowel=True), Phone("ʊ", glide=True)]
                i += 2
                continue
            if pair == "ei" and s in LA_EI:
                out += [Phone("ɛ", vowel=True), Phone("ɪ", glide=True)]
                i += 2
                continue
            if pair == "ui" and s in LA_UI:
                out += [Phone("ʊ", vowel=True), Phone("ɪ", glide=True)]
                i += 2
                continue
            if c in LA_LONG:
                out.append(Phone(LA_LONG[c], vowel=True, long=True))
            else:
                out.append(Phone(LA_SHORT[c], vowel=True))
            i += 1
            continue
        if c == "q" and d == "u":
            out += [Phone("k"), Phone("w")]
            i += 2
            continue
        if c == "g" and d == "u" and at(i - 1) == "n" and at(i + 2) in LA_VOWELS and at(i + 2):
            out += [Phone("ɡ"), Phone("w")]
            i += 2
            continue
        if d == "h" and c in "cptr":
            out.append(Phone({"c": "kʰ", "p": "pʰ", "t": "tʰ", "r": "r"}[c]))
            i += 2
            continue
        if c == "g" and d == "n":
            out.append(Phone("ŋ"))
        elif c == "n" and d and d in "cgqx":
            out.append(Phone("ŋ"))
        elif c == "x":
            out += [Phone("k"), Phone("s")]
        elif c == "z":
            out += [Phone("z", long=0 < i < len(s) - 1)]
        elif c == "v":
            out.append(Phone("w"))
        elif c in "ck":
            out.append(Phone("k"))
        elif c == "g":
            out.append(Phone("ɡ"))
        elif c in "bdfhlmnprst":
            out.append(Phone(c))
        i += 1
    out = merge_double(out)
    if final_m == "nasal" and len(out) > 2 and out[-1].ipa == "m" and out[-2].vowel:
        out.pop()
        out[-1].ipa = {"ʊ": "ũ", "a": "ã", "ɛ": "ẽ", "ɪ": "ĩ"}.get(out[-1].ipa, out[-1].ipa)
        out[-1].long = True
    if out and sum(p.vowel for p in out) == 1 and s not in LA_WEAK:
        next(p for p in out if p.vowel).stress = True
    else:
        stress_heavy(out, double=(), cluster_light=True)
        # An enclitic pulls the stress to the syllable before it: vīsne has only two syllables, so it keeps it.
    return out


# Esperanto.

EO = {
    "a": "a",
    "b": "b",
    "c": "ts",
    "ĉ": "tʃ",
    "d": "d",
    "e": "e",
    "f": "f",
    "g": "ɡ",
    "ĝ": "dʒ",
    "h": "h",
    "ĥ": "x",
    "i": "i",
    "j": "j",
    "ĵ": "ʒ",
    "k": "k",
    "l": "l",
    "m": "m",
    "n": "n",
    "o": "o",
    "p": "p",
    "r": "r",
    "s": "s",
    "ŝ": "ʃ",
    "t": "t",
    "u": "u",
    "ŭ": "w",
    "v": "v",
    "z": "z",
}
EO_WEAK = {"la", "l'", "kaj", "de", "al", "en", "kun", "por", "sen", "da", "aŭ", "ĉu", "ĉe", "je", "pri", "sed", "ke"}


def esperanto_word(text):
    s = unicodedata.normalize("NFC", text.lower())
    out = []
    for i, c in enumerate(s):
        if c not in EO:
            continue
        vowel = c in "aeiou"
        glide = c in "jŭ" and i > 0 and s[i - 1] in "aeou" and not (i + 1 < len(s) and s[i + 1] in "aeiou")
        out.append(Phone(EO[c], vowel=vowel, glide=glide))
    out = merge_double(out)
    n = nuclei(out)
    if not n:
        return out
    if s.endswith("'") and s != "l'":
        out[n[-1]].stress = True  # kaf' is kafo without its last vowel
    elif len(n) > 1:
        out[n[-2]].stress = True
    elif s not in EO_WEAK:
        out[n[0]].stress = True
    return out


# Sindarin.

SJN_PAIR = {"ch": "x", "dh": "ð", "th": "θ", "ph": "f", "lh": "ɬ", "rh": "r̥", "hw": "ʍ", "ng": "ŋ"}
SJN_ONE = {
    "b": "b",
    "c": "k",
    "k": "k",
    "d": "d",
    "g": "ɡ",
    "h": "h",
    "l": "l",
    "m": "m",
    "n": "n",
    "p": "p",
    "r": "r",
    "s": "s",
    "t": "t",
    "v": "v",
    "w": "w",
}
SJN_SHORT = {"a": "a", "e": "ɛ", "i": "i", "o": "ɔ", "u": "u", "y": "y"}
SJN_LONG = {"a": "a", "e": "ɛ", "i": "i", "o": "ɔ", "u": "u", "y": "y"}
SJN_DIPH = {"ae": "ɛ", "ai": "i", "ei": "i", "oe": "ɛ", "ui": "i", "au": "u", "aw": "u"}
SJN_WEAK = {"i", "a", "ah", "in", "e", "na", "o", "an", "egor", "ben", "en"}


def sindarin_word(text):
    if re.fullmatch(r"([aeiouy])\1\1+", text.lower()):  # the howl of a wolf: one long sound, and not seven short ones
        c = text[0].lower()
        howl = [Phone(SJN_LONG[c], vowel=True, long=True, stress=True), Phone(SJN_LONG[c], vowel=True, long=True)]
        return [Phone("w"), *howl] if c == "u" else howl
    s = unicodedata.normalize("NFD", text.lower())
    letters = []  # pairs of a letter and its mark
    for c in s:
        if unicodedata.combining(c):
            if letters:
                letters[-1][1] = c
        elif c.isalpha():
            letters.append([c, ""])
    out = []
    i = 0
    n = len(letters)

    def at(k):
        return letters[k][0] if 0 <= k < n else ""

    while i < n:
        c, mark = letters[i]
        d = at(i + 1)
        if c in SJN_SHORT:
            if c == "i" and i == 0 and d in SJN_SHORT and d and not mark:
                out.append(Phone("j"))
                i += 1
                continue
            if c + d in SJN_DIPH and not mark and not letters[i + 1][1]:
                out += [Phone(SJN_SHORT[c], vowel=True), Phone(SJN_DIPH[c + d], glide=True)]
                i += 2
                continue
            out.append(Phone((SJN_LONG if mark else SJN_SHORT)[c], vowel=True, long=bool(mark)))
            i += 1
            continue
        if c + d in SJN_PAIR:
            if c + d == "ng":
                if i == 0 or i + 2 == n:
                    out.append(Phone("ŋ"))
                else:
                    out += [Phone("ŋ"), Phone("ɡ")]
            else:
                out.append(Phone(SJN_PAIR[c + d]))
            i += 2
            continue
        if c == "f":
            # f is v at the end of a word and before n.
            out.append(Phone("v" if i == n - 1 or d == "n" else "f"))
        elif c == "n" and d in ("c", "g") and d:
            out.append(Phone("ŋ"))
        elif c in SJN_ONE:
            out.append(Phone(SJN_ONE[c]))
        i += 1
    out = merge_double(out)
    vowels = nuclei(out)
    if len(vowels) == 1:
        if text.lower() not in SJN_WEAK:
            out[vowels[0]].stress = True
    else:
        stress_heavy(out)
    if len(out) > 1 and out[-1].ipa == "w" and out[-2].long:  # têw: the voice drops a w here, and says a short u
        out[-1] = Phone("u", vowel=True)
    return out


TWO = ("tʃ", "dʒ", "ts", "kʰ", "pʰ", "tʰ", "r̥")


def from_ipa(ipa, text=""):
    """Read IPA that a person wrote for a line. A stress mark stands before the syllable."""
    names = split(text) if text else []
    words = []
    for k, piece in enumerate(unicodedata.normalize("NFC", ipa).split()):
        after = piece[-1] if piece[-1] in MARKS else ""
        core = piece.rstrip(MARKS)
        out, stress, i = [], False, 0
        while i < len(core):
            c = core[i]
            pair = core[i : i + 2]
            if c == "ˈ":
                stress = True
            elif c == "ː" and out:
                out[-1].long = True
            elif c in ".ˌ/[]":
                pass
            elif c == "\u032f" and out:  # the arch below a glide
                out[-1].glide, out[-1].vowel = True, False
            elif pair in TWO:
                out.append(Phone(pair))
                i += 1
            else:
                vowel = c in "aeiouyɛɔɪʊəøœæɑɐʌãẽĩõũ"
                out.append(Phone(c, vowel=vowel, stress=vowel and stress))
                stress = stress and not vowel
            i += 1
        words.append(Word(names[k].text if k < len(names) else core, out, after=after))
    return words


RULES = {"la": latin_word, "eo": esperanto_word, "sjn": sindarin_word}


def read(text, language, **options):
    """Give the words of a text with their sounds."""
    words = split(text)
    for w in words:
        w.phones = RULES[language](w.text, **options)
    return words


# The names of the letters, so that A is not read as the small word "a", and L-I-N-H is spelled.
LETTERS = dict(
    zip(
        "ABCDEFGHIJKLMNOPQRSTUVWXYZ",
        (
            "ˈA bˈi sˈi dˈi ˈi ˈɛf ʤˈi ˈAʧ ˈI ʤˈA kˈA ˈɛl ˈɛm "
            "ˈɛn ˈO pˈi kjˈu ˈɑɹ ˈɛs tˈi jˈu vˈi dˈʌbᵊljˌu ˈɛks wˈI zˈi"
        ).split(),
        strict=False,
    )
)


def letter_names(text, british=False):
    """Give an English letter that stands alone, or a spelled name, the sounds of the names of the letters."""
    names = {**LETTERS, "R": "ˈɑː", "Z": "zˈɛd"} if british else LETTERS
    if re.fullmatch(r"\W*[A-Z]\W*", text):
        return re.sub(r"[A-Z]", lambda m: f"[{m.group()}](/{names[m.group()]}/)", text)
    return re.sub(
        r"\b[A-Z](?:-[A-Z])+\b", lambda m: ", ".join(f"[{c}](/{names[c]}/)" for c in m.group().split("-")), text
    )
