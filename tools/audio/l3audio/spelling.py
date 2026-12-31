"""The sounds of a line in the languages for which espeak-ng knows the spelling. Runs in venv/speech.

Kokoro and Kitten TTS learned these languages from the output of espeak, so they need the same symbols here.
"""

import itertools
import re
import unicodedata

# The lessons teach the Spanish of Mexico and the Portuguese of Brazil.
VOICE = {"es": "es-419", "pt": "pt-br", "fr": "fr-fr", "it": "it", "de": "de", "hi": "hi", "ko": "ko"}

# What espeak writes and the models do not know. The list is the one of kittenml 0.9.9 (Apache-2.0).
FOLD = dict.fromkeys("\u032a\u0329\u030d\u032f{}[]¿¡«»‘’'~·#", "")
FOLD.update({"ɭ": "l", "ɫ": "l", "ɵ": "ø", "ε": "ɛ", "g": "ɡ", "\u202f": " ", "\u2009": " ", "\t": " "})

# Names from other languages and noises, which espeak reads by the rules of the language or as letters. The names keep
# the sound that the people of the lesson say: "Hà. Con jota: Ja."
WORDS = {
    "es": {"hà": "xˈa", "huế": "xwˈe"},
    "pt": {"hải": "xˈI", "hạnh": "xˈɐ̃ɲ", "é": "ˈɛ", "ô": "ˈo"},
    "fr": {"êtesss": "ˈɛtəs"},
}
NOISES = [
    ("(?:s+h{2,}|sh+)", "ʃːː"),
    ("z{3,}", "zːː"),
    ("b?r{3,}m", "brːːˈum"),
    ("[kg]?r{3,}", "krːː"),
    ("a{3,}h*", "ˈaːː"),
]
NOISES += [("(d?)ri{2,}n+g?", "rˈiːŋ")]

SIGNS = {
    "ㅏ": "아",
    "ㅑ": "야",
    "ㅓ": "어",
    "ㅕ": "여",
    "ㅗ": "오",
    "ㅛ": "요",
    "ㅜ": "우",
    "ㅠ": "유",
    "ㅡ": "으",
    "ㅣ": "이",
}
SIGNS |= {"-ा": "आ", "-ि": "इ", "-ी": "ई", "-ु": "उ", "-ू": "ऊ", "-े": "ए", "-ै": "ऐ", "-ो": "ओ", "-ौ": "औ"}

G2P = {}


def tidy(text):
    """The words that a voice can say, without what is only for the eye."""
    text = re.sub(r"[\u00a0\u202f\u2009]", " ", text)
    text = re.sub(r"\s*[«»“”„]\s*", " ", text)  # in French they stand in most lines
    text = re.sub(r"\s[+=]\s", ", ", text)  # ㄴ + ㅏ = 나
    text = re.sub("-[\u093e-\u094c]|[ㅏ-ㅣ]", lambda m: SIGNS.get(m.group(), m.group()), text)
    # GRA-cias shows the strong syllable, and the voice says one word
    text = re.sub(r"\b[^\W\d_]+(?:-[^\W\d_]+)+\b", lambda m: strong(m.group()), text)
    return re.sub(r"\s+(?=[?!:;,.])", "", re.sub(r"\s+", " ", text)).strip()


def strong(word):
    parts = word.split("-")
    return "".join(parts).lower() if {p.isupper() for p in parts} == {True, False} else word


def fold(ipa):
    return "".join(FOLD.get(c, c) for c in ipa).strip()


def hindi(text, ipa):
    """espeak writes the r that beats the tongue as "r.", with the sign of a full stop."""
    ipa = re.sub(r"r\.(?=[^\s.,?!;:…])", "ɽ", ipa.replace("r.h", "ɽʰ"))
    return ipa.replace("r.", "ɽ") if re.search("[\u095c\u095d]|[\u0921\u0922]\u093c", text) else ipa


def known(word, language):
    """The sound of a word that espeak must not see, or None."""
    low = unicodedata.normalize("NFC", word).lower()
    return WORDS.get(language, {}).get(low) or next((ipa for n, ipa in NOISES if re.fullmatch(n, low)), None)


def espeak(text, language):
    from misaki import espeak

    if language not in G2P:
        G2P[language] = espeak.EspeakG2P(language=VOICE[language])
    return fold(G2P[language](text)[0] or "")


def sounds(text, language, say=espeak):
    """The symbols for the line. `say` gives the sounds of a piece of text."""
    text = tidy(text)
    if language == "ko":
        text = korean_numbers(text)
    if language == "hi":
        text = text.replace("।", ".").replace("॥", ".")
    parts = [(known(p, language), p) for p in re.split(r"([^\W\d_]+)", unicodedata.normalize("NFC", text))]
    out = []
    for name, group in itertools.groupby(parts, key=lambda p: p[0]):
        piece = "".join(p for _, p in group)
        if name is None and re.search(r"\w", piece):
            name = " " * (piece[0] == " ") + say(piece, language) + " " * (piece[-1] == " ")
        out.append(piece if name is None else name)
    ipa = "".join(out).strip()
    return hindi(text, ipa) if language == "hi" else ipa


KO_ONE = ["", "한", "두", "세", "네", "다섯", "여섯", "일곱", "여덟", "아홉"]
KO_TEN = ["", "열", "스물", "서른", "마흔"]


def korean_numbers(text):
    """Digits as Korean words. Korean has other numbers for things and hours than for minutes, floors and money."""
    from num2words import num2words

    def things(m):
        n = int(m.group(1))
        word = "스무" if n == 20 else KO_TEN[n // 10] + KO_ONE[n % 10] if 0 < n < 50 else num2words(n, lang="ko")
        return word + m.group(2)

    text = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", text)
    text = re.sub(r"(\d+)(\s*(?:개|잔|명|시|살|마리|병|권|장|사람|시간|그릇|달|번)(?!\d))", things, text)
    return re.sub(r"\d+", lambda m: num2words(int(m.group()), lang="ko"), text)


def signs(text):
    return re.sub(r"[^\u4e00-\u9fff]", "", text)


def parts_of(reading):
    """The syllables of a line of pinyin. A Chinese sign in it is a part too."""
    pieces = re.findall("[\u4e00-\u9fff]|(?:(?![\u4e00-\u9fff])[^\\W\\d_])+", reading.lower())
    return [x for w in pieces for x in ([w] if signs(w) else every_syllable(w))]


def by_word(text, reading):
    """A reading of the whole line, as "nǐ hǎo, lǎobǎn", for each word of the line.

    Without a sure match, no reading. A lesson can leave out the reading of a known sign, as in "tā吃fěn". Then the
    word of this sign gets no reading, and the engine reads it itself.
    """
    import jieba

    parts = parts_of(reading)
    if len(parts) != len(signs(text)):
        return None, None
    words, out, at = [], [], 0
    for w in jieba.lcut(text):
        n = len(signs(w))
        if n and n == len(w) and not signs("".join(parts[at : at + n])):
            words.append(w)
            out.append(" ".join(parts[at : at + n]))
        at += n
    return words, out


def every_syllable(word):
    for n in range(1, len(word) + 1):
        parts = syllables(word, n) if n > 1 else None
        if parts:
            return parts
    return [unicodedata.normalize("NFC", word)]


def syllables(pinyin, count):
    """Cut háishi into hái and shi, when there is exactly one good way to cut it in `count` parts."""
    if count == 1:
        return [pinyin.strip()]
    flat = unicodedata.normalize("NFC", pinyin.replace("'", " ").strip())
    if len(flat.split()) == count:
        return flat.split()

    def base(c):
        return unicodedata.normalize("NFD", c)[0]

    part = re.compile(
        r"(?:zh|ch|sh|[bpmfdtnlgkhjqxrzcsyw])?(?:iang|iong|uang|ang|eng|ing|ong|ian|iao|uai|uan|ai|an|ao|ei|en|er|ia|ie|in|iu|ou|ua|ue|ui|un|uo|a|e|i|o|u)(?![aeiou])"
    )
    out = []
    for word in flat.split():
        plain = "".join(base(c) for c in word)
        spans = [m.span() for m in part.finditer(plain)]
        if "".join(plain[a:b] for a, b in spans) != plain:
            return None
        out += [word[a:b] for a, b in spans]
    return out if len(out) == count else None
