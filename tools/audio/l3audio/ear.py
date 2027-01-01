"""Listen to a clip with Whisper: what did it say, and when did each word start and end.

`python -m l3audio.ear` listens for another computer: one JSON object for each line, in and out. See `FarEar`.
"""

import base64
import json
import os
import re
import shlex
import subprocess
import sys
import time
import unicodedata

from . import spelling

EAR = os.environ.get("L3_EAR", "deepdml/faster-whisper-large-v3-turbo-ct2")
THREADS = int(os.environ.get("L3_THREADS", "3"))

# Vietnamese spellings with the same sound in Ho Chi Minh City are not a mistake of the voice.
VI_MARK = {
    "òa": "oà",
    "óa": "oá",
    "ỏa": "oả",
    "õa": "oã",
    "ọa": "oạ",
    "òe": "oè",
    "óe": "oé",
    "ỏe": "oẻ",
    "õe": "oẽ",
    "ọe": "oẹ",
    "ùy": "uỳ",
    "úy": "uý",
    "ủy": "uỷ",
    "ũy": "uỹ",
    "ụy": "uỵ",
}


def plain(text):
    text = unicodedata.normalize("NFC", unicodedata.normalize("NFKC", text)).lower()
    text = text.replace("'", "").replace("’", "")
    return " ".join(re.sub(r"[^\w\s]", " ", text).split())


def letters(part):
    """The letters of a part of a syllable, without its tone."""
    return re.sub("[\u0300\u0301\u0309\u0303\u0323]", "", unicodedata.normalize("NFD", part))


def southern(word):
    """One spelling for the sounds that are the same in the south: d gi v, ending n ng, ending t c, hỏi and ngã."""
    s = unicodedata.normalize("NFD", word).replace("\u0303", "\u0309")
    s = unicodedata.normalize("NFC", s)
    s = re.sub(r"^(gi(?=[^\W\d_])|d|v)", "d", s)
    s = re.sub(r"^qu", "w", s)
    # an and ang, at and ac are one sound; so are ăn, ân, on, ôn, ơn, un and the vowels in two parts. Not after i and ê.
    m = re.fullmatch(r"(.*[^\W\d_])(ng|n|c|t)", s)
    if m and not re.search("(^|[^iy])e\u0302$|[iy]$", letters(m[1])):
        s = m[1] + ("ng" if m[2] in ("n", "ng") else "c")
    return s


def edits(a, b):
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        before, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            before, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, before + (x != y))
    return row[-1]


NUMBERS = {}


# Words that sound the same. The first one stands for all of them.
SAME = {
    "en": {
        "lynn": "linh",
        "lin": "linh",
        "lyn": "linh",
        "way": "wei",
        "weigh": "wei",
        "high": "hi",
        "kate": "cate",
        "okay": "ok",
        "buy": "bye",
        "by": "bye",
        "grey": "gray",
    },
    "es": {"hà": "ja", "ha": "ja", "já": "ja", "jah": "ja", "huế": "hue", "jue": "hue", "hué": "hue", "we": "hue"},
    "pt": {"hải": "hai", "rai": "hai", "rái": "hai", "hạnh": "hanh"},
    "fr": {"vi": "vy", "élène": "hélène", "vousss": "vous", "êtesss": "êtes"},
}


def units(text, language):
    """What to compare: syllables with tone for zh, syllables for ko, kana for ja, words for the others."""
    if language == "en":
        text = re.sub(
            r"\b\w(?:[-. ]+\w\b)+", lambda m: re.sub(r"[-. ]", "", m.group()), text
        )  # L-I-N-H is one word for Whisper
    text = plain(text)
    if language == "zh":
        import cn2an
        from pypinyin import Style, lazy_pinyin

        text = cn2an.transform(text, "an2cn")
        return [p for p in lazy_pinyin(re.sub(r"\s", "", text), style=Style.TONE3, neutral_tone_with_five=True)]
    if language == "ja":
        import pyopenjtalk

        kana = pyopenjtalk.g2p(re.sub(r"\s", "", text), kana=True).replace("ヲ", "オ").replace("’", "")
        return list(re.sub(r"(?<=[オコソトノホモヨロゴゾドボポョ])ウ|(?<=[エケセテネヘメレゲゼデベペ])イ", "ー", kana))
    if language == "ko":  # Whisper puts the spaces of Korean in other places than the lesson
        return list(re.sub(r"\s", "", spelling.korean_numbers(text)))
    if language in ("en", "es", "pt", "fr", "it", "de"):
        from num2words import num2words

        name = {"pt": "pt_BR"}.get(language, language)
        text = re.sub(r"\d+", lambda m: plain(num2words(int(m.group()), lang=name)), text)
        text = re.sub(r"\bo k\b", "ok", text)
    words = [SAME.get(language, {}).get(w, w) for w in text.split()]
    if language == "vi":
        out = []
        for w in words:
            for a, b in VI_MARK.items():
                w = w.replace(a, b)
            if w.isdigit():
                from sea_g2p import Normalizer

                out += plain(Normalizer().normalize(w)).split()
            else:
                out.append(w)
        return out
    return words


def without_tone(text):
    """The syllables of a Chinese text without their tones."""
    return [p[:-1] for p in units(text, "zh")]


def error(want, heard, language):
    """The share of wrong units. For Vietnamese also the share after joining the sounds that are one in the south."""
    a, b = units(want, language), units(heard, language)
    rate = edits(a, b) / max(len(a), 1)
    if language == "vi" and rate:
        rate = min(rate, edits([southern(w) for w in a], [southern(w) for w in b]) / max(len(a), 1))
    return rate


# The model that hears sounds writes near sounds in other ways than the rules. Here they count as one.
NEAR = dict(zip("ɪyʏɨjʊɯwɛəɜɔɒɐɑæʌɾɹʁʀɻɡɣɫβʋχç", "iiiiiuuueeeooaaaarrrrrgglvvxx", strict=True))


def broad(ipa):
    """The sounds of a text in IPA without stress, length and small differences."""
    s = re.sub("[̀-ͯʰʲˠ]", "", unicodedata.normalize("NFD", ipa))
    return [NEAR.get(c, c) for c in s if c.isalpha() and c not in "ːˈˌ"]


def sound_error(want, heard):
    """(wrong sounds, all sounds). A quarter of the sounds of a line can be wrong before the voice gets the blame."""
    a, b = broad(want), broad(heard)
    return edits(a, b), len(a)


def by_line(texts, heard, language):
    """The number of wrong units in each text, when Whisper heard all of them one after the other.

    A unit that Whisper adds between two texts counts for both of them.
    """
    want, owner = [], []
    for k, text in enumerate(texts):
        u = units(text, language)
        want += u
        owner += [k] * len(u)
    got = units(heard, language)
    if language == "vi":
        want, got = [southern(w) for w in want], [southern(w) for w in got]
    n, m = len(want), len(got)
    cost = [[i + j if not i or not j else 0 for j in range(m + 1)] for i in range(n + 1)]
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            cost[i][j] = min(cost[i - 1][j] + 1, cost[i][j - 1] + 1, cost[i - 1][j - 1] + (want[i - 1] != got[j - 1]))
    wrong = [0] * len(texts)
    i, j = n, m
    while i or j:
        if i and j and cost[i][j] == cost[i - 1][j - 1] + (want[i - 1] != got[j - 1]):
            wrong[owner[i - 1]] += want[i - 1] != got[j - 1]
            i, j = i - 1, j - 1
        elif i and cost[i][j] == cost[i - 1][j] + 1:
            wrong[owner[i - 1]] += 1
            i -= 1
        else:
            for k in {owner[i - 1] if i else owner[0], owner[i] if i < n else owner[-1]}:
                wrong[k] += 1
            j -= 1
    return wrong


def cut_pieces(texts, pieces):
    """The pieces of Whisper for each text, letter by letter. None for a text whose letters are not all there."""
    chars = []
    for p, a, b in pieces:
        t = "".join(p.split())
        chars += [(c, a + (b - a) * i / len(t), a + (b - a) * (i + 1) / len(t)) for i, c in enumerate(t)]
    out, at = [], 0
    for text in texts:
        flat = "".join(text.split())
        mine = chars[at : at + len(flat)]
        at += len(flat)
        out.append(mine if "".join(c for c, _, _ in mine) == flat else None)
    return out


def at_16k(x48):
    import numpy as np
    import soxr

    return soxr.resample(np.asarray(x48, dtype=np.float32), 48000, 16000)


class Ear:
    def __init__(self):
        from faster_whisper import WhisperModel

        self.m = WhisperModel(EAR, device="cpu", compute_type="int8", cpu_threads=THREADS)

    def listen(self, x48, language, text="", whole=False):
        """x48 is a clip at 48 kHz, up to 29 s. Return what Whisper hears and the times of the words of `text`."""
        return self.listen16(at_16k(x48), language, text, whole)

    def listen16(self, x, language, text="", whole=False):
        import numpy as np
        from faster_whisper.audio import pad_or_trim
        from faster_whisper.tokenizer import Tokenizer

        x = np.concatenate([np.zeros(3200, dtype=np.float32), x])  # Whisper is not good at a clip that starts at once
        m = self.m
        features = m.feature_extractor(x)
        size = min(len(x) // 160 + 1, features.shape[-1], 3000)
        # Whisper wants a window of 30 s. A window of 10 s is about seven times faster and good enough for a first
        # look.
        window = next(w for w in (1000, 1500, 3000) if size < w * 0.85 or w == 3000)
        if whole:
            window = min(window * 3 // 2, 3000)
        encoded = m.encode(pad_or_trim(features, window))
        t = Tokenizer(m.hf_tokenizer, m.model.is_multilingual, task="transcribe", language=language)
        got = m.model.generate(
            encoded, [[*t.sot_sequence, t.no_timestamps]], beam_size=5, suppress_tokens=[-1], return_scores=True
        )[0]
        self.last = encoded, t, size
        heard = t.decode(got.sequences_ids[0]).strip()
        words = []
        if text:
            text = text.upper() if len(text) == 1 else text  # the name of a letter
            tokens = t.encode(" " + text if language not in ("zh", "ja") else text)
            found = m.model.align(encoded, t.sot_sequence, [tokens], [size], median_filter_width=7)[0]
            ids = np.array([p[0] for p in found.alignments])
            at = np.array([p[1] for p in found.alignments])
            pieces, groups = t.split_to_word_tokens(tokens + [t.eot])
            edges = np.pad(np.cumsum([len(g) for g in groups[:-1]]), (1, 0))
            jump = np.pad(np.diff(ids), (1, 0), constant_values=1).astype(bool)
            times = at[jump] / 50.0
            for k, p in enumerate(pieces[:-1]):
                a, b = times[min(edges[k], len(times) - 1)], times[min(edges[k + 1], len(times) - 1)]
                words.append([p, float(a) - 0.2, float(b) - 0.2])
        return heard, words

    def choose(self, language, options):
        """How well does each text fit the clip of the last call? Return a share for each text, together 1."""
        import numpy as np

        encoded, t, size = self.last
        score = []
        for text in options:
            text = text.upper() if len(text) == 1 else text  # the name of a letter
            tokens = t.encode(" " + text if language not in ("zh", "ja") else text)
            p = self.m.model.align(encoded, t.sot_sequence, [tokens], [size], median_filter_width=7)[0].text_token_probs
            score.append(float(np.sum(np.log(np.maximum(p, 1e-9)))))
        share = np.exp(np.array(score) - max(score))
        return dict(zip(options, (share / share.sum()).tolist(), strict=False))


class FarEar:
    """Whisper on another computer. `command` starts `python -m l3audio.ear` there, for example with ssh."""

    def __init__(self, command, tries=40, wait=30):
        self.command, self.tries, self.wait = shlex.split(command), tries, wait
        self.p = self.sound = None

    def ask(self, **job):
        """The answer to one question. When the other computer stops, for example because its memory is full, wait."""
        for k in range(self.tries):
            if k:
                time.sleep(self.wait)
            new = self.p is None or self.p.poll() is not None
            if new:
                self.p = subprocess.Popen(self.command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
            try:
                if new and "options" in job and self.sound:
                    self.say(self.sound)  # it chooses for the last clip, so it must hear this clip again
                answer = self.say(job)
            except (BrokenPipeError, EOFError):
                self.p.kill()
                self.p.wait()
                continue
            if "error" in answer:
                raise RuntimeError(f"ear: {answer['error']}")
            return answer["answer"]
        raise SystemExit("the ear on the other computer does not answer")

    def say(self, job):
        self.p.stdin.write(json.dumps(job, ensure_ascii=False) + "\n")
        self.p.stdin.flush()
        line = self.p.stdout.readline()
        if not line:
            raise EOFError
        return json.loads(line)

    def listen(self, x48, language, text="", whole=False):
        import numpy as np

        x = (np.clip(at_16k(x48), -1, 1) * 32767).astype("<i2").tobytes()
        self.sound = dict(sound=base64.b64encode(x).decode(), language=language, text=text, whole=whole)
        return self.ask(**self.sound)

    def choose(self, language, options):
        return self.ask(language=language, options=options)


def open_ear():
    command = os.environ.get("L3_EAR_COMMAND")
    return FarEar(command) if command else Ear()


def serve(ear, lines, out):
    """Answer the questions of a `FarEar`."""
    for line in lines:
        job = json.loads(line)
        try:
            if "options" in job:
                answer = ear.choose(job["language"], job["options"])
            else:
                import numpy as np

                x = np.frombuffer(base64.b64decode(job["sound"]), dtype="<i2").astype(np.float32) / 32767
                answer = ear.listen16(x, job["language"], job["text"], job["whole"])
            reply = {"answer": answer}
        except Exception as e:
            reply = {"error": f"{type(e).__name__}: {e}"}
        print(json.dumps(reply, ensure_ascii=False), file=out, flush=True)


VI_ALL = ["", "\u0300", "\u0301", "\u0309", "\u0323"]


KO_FIRST = (
    (0, 1, 15),
    (3, 4, 16),
    (7, 8, 17),
    (9, 10),
    (12, 13, 14),
)  # ㄱㄲㅋ ㄷㄸㅌ ㅂㅃㅍ ㅅㅆ ㅈㅉㅊ, places in Unicode


def rivals(word, language):
    """The words that a learner must not hear in the place of this one: the same syllable with another tone, the
    other length of a vowel, or in Korean the plain, the tense and the breathy form of the first consonant.
    """
    w = plain(word)
    if language == "ko" and 0 < len(w) < 3 and "가" <= w[0] <= "힣":
        first, rest = divmod(ord(w[0]) - 0xAC00, 588)
        group = next((g for g in KO_FIRST if first in g), (first,))
        return [w] + [chr(0xAC00 + k * 588 + rest) + w[1:] for k in group if k != first]
    if language == "en" and len(w) == 1:
        return [w] + [c for c in "abcdefghijklmnopqrstuvwxyz" if c != w]
    if language == "vi" and " " not in w:
        d = unicodedata.normalize("NFD", w)
        bare = re.sub("[\u0300\u0301\u0309\u0303\u0323]", "", d)
        k = [i for i, c in enumerate(bare) if c in "aeiouy"]
        if not k:
            return [w]
        old = next((c for c in d if c in "\u0300\u0301\u0309\u0303\u0323"), "")
        at = d.index(old) if old else None
        if at is None:  # put the mark on the main vowel: the one with a hat or a horn, or the last one before an ending
            nuclei = [i for i in k if i + 1 < len(bare) and unicodedata.combining(bare[i + 1])] or k
            start = nuclei[-1] if (nuclei != k or bare[-1] not in "aeiouy" or len(k) == 1) else k[-2]
            at = start + 1
        while at < len(bare) and unicodedata.combining(bare[at]):
            at += 1  # the tone comes after a hat or a horn
        tones = ["\u0301", "\u0323"] if re.search(r"(p|t|c|ch)$", bare) else VI_ALL
        out = [w]
        for m in tones:
            v = unicodedata.normalize("NFC", bare[:at] + m + bare[at:])
            if southern(v) != southern(w):
                out.append(v)
        return out
    return [w]


def words_of(text, pieces, language, known=None, speech=(0.0, 1e9)):
    """Join the pieces of Whisper to the words of the text.

    For zh and ja, `known` is the list of words of the line.
    """
    start, stop = speech
    chars = []  # each letter of the text with a time
    for p, a, b in pieces:
        s = p.strip()
        n = max(len(s), 1)
        for i, c in enumerate(s):
            chars.append((c, a + (b - a) * i / n, a + (b - a) * (i + 1) / n))
    flat = "".join(c for c, _, _ in chars)
    if language in ("zh", "ja"):
        names = list(known or [])
        at, out = 0, []
        for w in names:
            i = flat.find(w, at)
            if i < 0:
                continue
            out.append((w, i, i + len(w)))
            at = i + len(w)
        covered = set(k for _, i, j in out for k in range(i, j))
        if not out or len(covered) < 0.6 * sum(c.isalnum() for c in flat):
            out = [(c, i, i + 1) for i, c in enumerate(flat) if c.isalnum()]
    else:
        at, out = 0, []
        for w in text.split():
            i = flat.find(w, at)
            if i < 0:
                return []
            core = re.sub(r"^\W+|\W+$", "", w)
            at = i + len(w)
            if core:
                k = i + w.find(core)
                out.append((core, k, k + len(core)))
    done = []
    for w, i, j in out:
        a, b = max(chars[i][1], start), min(chars[j - 1][2], stop)
        if done:
            a = max(a, done[-1][2])
        done.append([w, round(a, 3), round(max(b, a + 0.03), 3)])
    if done:
        done[0][1] = round(start, 3) if done[0][1] < start + 0.35 else done[0][1]
    return done


if __name__ == "__main__":
    serve(Ear(), sys.stdin, sys.stdout)
