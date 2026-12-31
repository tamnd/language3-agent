"""Speak with Kokoro. Runs in its own Python environment (venv/speech).

Reads one JSON object for each line: {"language", "text", "reading"?, "ipa"?, "voice", "speed", "take", "out",
"rate"?}.
Writes a WAV file of 24 kHz to "out" and prints one JSON object for each line: {"ok", "phones", "words"?, "sounds"?,
...}.

For Latin, Esperanto and Sindarin the sounds come from l3audio/phones.py. The length of each sound can be set here,
because Kokoro first predicts the length of every sound and then makes the voice. So a long vowel is long by rule, not
by luck. For Japanese the pitch of each beat is set in the same way from the accent of the dictionary.
"""

import json
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import numpy as np
import soundfile
import torch
from l3audio import phones, sound, spelling

RATE = 24000
FRAME = 600  # samples for each frame of the length model
THREADS = int(os.environ.get("L3_THREADS", "3"))
torch.set_num_threads(THREADS)
torch.set_flush_denormal(True)  # without this the pitch model can take minutes for one short line

V10 = "hexgrad/Kokoro-82M"
V11 = "hexgrad/Kokoro-82M-v1.1-zh"
LATIN = "tlousky/latinlingo-classical-latin-tts"

# From IPA to the symbols that Kokoro knows.
SYMBOL = {
    "ts": "ʦ",
    "tʃ": "ʧ",
    "dʒ": "ʤ",
    "ɬ": "hl",
    "ʍ": "hw",
    "r̥": "hr",
    "kʰ": "kʰ",
    "pʰ": "pʰ",
    "tʰ": "tʰ",
    "ũ": "ũ",
    "ã": "ã",
    "ẽ": "ẽ",
    "ĩ": "ĩ",
}


class Models:
    def __init__(self):
        self.models = {}
        self.packs = {}
        self.g2p = {}

    def model(self, repo):
        if repo not in self.models:
            from huggingface_hub import hf_hub_download
            from kokoro import KModel

            if repo == LATIN:
                m = KModel(repo_id=V10)
                state = torch.load(
                    hf_hub_download(LATIN, "kokoro_latin_ft_v3.pt"), map_location="cpu", weights_only=True
                )
                whole = {k: v.float() if v.is_floating_point() else v for k, v in state["model"].items()}
                m.load_state_dict(whole)
                self.packs[repo, "la_classica"] = state["voices"].float().reshape(-1, 1, 256)
            else:
                m = KModel(repo_id=repo)
            self.models[repo] = m.eval()
        return self.models[repo]

    def pack(self, repo, name):
        """A voice, or a mixture as if_sara:0.6+ff_siwis:0.4."""
        self.model(repo)
        if (repo, name) not in self.packs:
            from huggingface_hub import hf_hub_download

            total, weight = 0, 0
            for part in name.split("+"):
                one, _, w = part.partition(":")
                w = float(w or 1)
                if (repo, one) in self.packs:
                    v = self.packs[repo, one]
                else:
                    home = V10 if repo == LATIN else repo
                    v = torch.load(hf_hub_download(home, f"voices/{one}.pt"), weights_only=True)
                total, weight = total + w * v, weight + w
            self.packs[repo, name] = total / weight
        return self.packs[repo, name]


M = Models()


def constructed(job):
    """The tokens of a line of Latin, Esperanto or Sindarin."""
    language = job["language"]
    text = job.get("reading") or job["text"]
    words = phones.from_ipa(job["ipa"], text) if job.get("ipa") else phones.read(text, language)
    tokens = []
    for k, w in enumerate(words):
        for p in w.phones:
            if p.stress:
                tokens.append(dict(s="ˈ", kind="mark", word=k))
            for n, c in enumerate(SYMBOL.get(p.ipa, p.ipa)):
                kind = "glide" if p.glide else "vowel" if p.vowel else "consonant"
                tokens.append(dict(s=c, kind=kind, word=k, long=p.long, stress=p.stress, part=n))
            if p.long:
                tokens.append(dict(s="ː", kind="length", word=k, of=tokens[-1]["kind"]))
        if w.after:
            tokens.append(dict(s=w.after, kind="pause", word=-1))
        if k < len(words) - 1:
            tokens.append(dict(s=" ", kind="space", word=-1))
    return words, tokens, phones.ipa(words)


EARLY = 2  # frames: the hiss of an s comes 50 to 60 ms before the time that the model planned, in each voice
LONG = 2.4  # A long vowel against a short one. In the sound this gives about 2, because the borders are not sharp.


def shape(tokens, length, speed, language):
    """Set the length of the sounds, in frames. `length` is what the model wants."""
    want = length.copy()
    short = [length[i] for i, t in enumerate(tokens) if t["kind"] == "vowel" and not t["long"]]
    single = [length[i] for i, t in enumerate(tokens) if t["kind"] == "consonant" and not t["long"]]
    v = float(np.median(short)) if short else 3.4 / speed
    v = min(max(v, 2.6 / speed), 4.4 / speed)
    c = float(np.median(single)) if single else 2.8 / speed
    c = min(max(c, 2.2 / speed), 3.6 / speed)
    lengths = any(t.get("long") for t in tokens) or language in ("la", "sjn")
    for i, t in enumerate(tokens):
        last = (
            i + 1 >= len(tokens)
            or tokens[i + 1]["kind"] in ("pause",)
            or (tokens[i + 1]["kind"] == "length" and (i + 2 >= len(tokens) or tokens[i + 2]["kind"] == "pause"))
        )
        if t["kind"] == "vowel" and lengths:
            if t["long"]:
                total = max(length[i] + length[i + 1], LONG * v)
                total = min(total, 2.9 * v if last else 2.6 * v)
                want[i] = max(total * 0.55, 1)
                want[i + 1] = max(total * 0.45, 1)
            else:
                want[i] = min(max(length[i], 0.8 * v), 1.2 * v)
                if i + 1 < len(tokens) and tokens[i + 1]["kind"] == "glide":  # a diphthong is as long as a long vowel
                    total = min(max(length[i] + length[i + 1], LONG * v), 2.9 * v)
                    want[i], want[i + 1] = total * 0.55, total * 0.45
        elif t["kind"] == "consonant" and t["long"] and i + 1 < len(tokens) and tokens[i + 1]["kind"] == "length":
            total = max(length[i] + length[i + 1], 2.2 * c)
            want[i] = max(total * 0.5, 1)
            want[i + 1] = max(total * 0.5, 1)
        elif t["kind"] == "mark" and lengths:
            want[i] = 1  # the mark of the stress sounds as a part of the vowel, so it must not make a short one long
        elif t["kind"] == "consonant":
            # A long hum at the end sounds as if a vowel or a p follows.
            want[i] = min(length[i], (1.1 if last and t["s"] in "mn" else 1.6) * c)
        elif t["kind"] == "space":
            want[i] = min(max(length[i], 1), 3 / speed)
    return want


def frames(want):
    """Round to frames and carry the rest, so that a line keeps its length."""
    out, rest = [], 0.0
    for w in want:
        n = max(1, int(round(w + rest)))
        rest += w - n
        rest = max(-0.5, min(0.5, rest))
        out.append(n)
    return out


HEP = None


def japanese(job):
    """The tokens of a line of Japanese, with the pitch of each beat."""
    global HEP
    import pyopenjtalk
    from misaki.cutlet import HEPBURN
    from misaki.ja import JAG2P

    HEP = HEPBURN
    text = job["reading"] if job.get("say_reading") else job["text"]
    phrases, marks = [], []
    chain = None
    for word in pyopenjtalk.run_frontend(text):
        n = word["mora_size"]
        if n <= 0:
            c = word["string"].translate(str.maketrans("、。！？，．", ",.!?,."))
            if c in ",.!?":
                phrases.append(dict(mark=c))
            chain = None
            continue
        moras = [m for m in JAG2P.pron2moras(word["pron"])]
        if chain is not None and (word["chain_flag"] == 1 or moras[0] == "ー"):
            chain["moras"] += moras
            chain["text"] += word["string"]
        else:
            chain = dict(moras=list(moras), acc=word["acc"], text=word["string"])
            phrases.append(chain)
    for p in phrases:
        if "mark" in p:
            continue
        n, a = len(p["moras"]), p["acc"]
        if a == 0 or a > n:
            p["high"] = [i > 0 or n == 1 for i in range(n)]
        else:
            p["high"] = [(i < a and (i > 0 or a == 1)) for i in range(n)]
    tokens, words = [], []
    beat = 0
    beats = []
    flat = []
    for k, p in enumerate(phrases):
        if "mark" in p:
            if tokens and tokens[-1]["kind"] == "space":
                tokens.pop()
            tokens.append(dict(s=p["mark"], kind="pause", word=-1))
            tokens.append(dict(s=" ", kind="space", word=-1))
            continue
        for j, m in enumerate(p["moras"]):
            flat.append((m, len(words), p["high"][j], p))
        words.append(p)
        here = len(words) - 1
        kana = ["".join(chr(ord(x) - 96) if "ァ" <= x <= "ヶ" else x for x in m) for m in p["moras"]]
        rest = next((q for q in phrases[k + 1 : k + 2]), None)
        after = "" if rest is None or "mark" in rest else rest["moras"][0]
        after = "".join(chr(ord(x) - 96) if "ァ" <= x <= "ヶ" else x for x in after)
        for j, m in enumerate(kana):
            nk = kana[j + 1] if j + 1 < len(kana) else after
            if m == "ー":
                s = "ː"
            elif m == "っ":
                s = "ʔ"
            elif m == "ん":
                t = HEPBURN.get(nk, "")
                s = (
                    "m"
                    if t[:1] in ("m", "p", "b") and t
                    else "ŋ"
                    if t[:1] in ("k", "ɡ") and t
                    else "ɲ"
                    if t[:1] in ("ɲ", "ʨ", "ʥ") and t
                    else "n"
                    if t[:1] in tuple("ntdɾz") and t
                    else "ɴ"
                )
            else:
                s = HEPBURN.get(m) or "".join(HEPBURN.get(x, "") for x in m)
            for c in s:
                tokens.append(dict(s=c, kind="mora", word=here, beat=beat))
            beats.append(dict(kana=m, high=p["high"][j], word=here))
            beat += 1
        tokens.append(dict(s=" ", kind="space", word=-1))
    while tokens and tokens[-1]["kind"] == "space":
        tokens.pop()
    question = bool(tokens and tokens[-1]["s"] == "?")
    marks = " ".join(
        "".join(
            ("↑" if h and (i == 0 or not p["high"][i - 1]) else "↓" if i and not h and p["high"][i - 1] else "") + m
            for i, (m, h) in enumerate(zip(p["moras"], p["high"], strict=False))
        )
        + ("↓" if p["acc"] and p["acc"] == len(p["moras"]) else "")
        for p in words
    )
    return words, tokens, marks, beats, question


def japanese_pitch(f0, tokens, count, beats, question, amount=0.85):
    """Change the pitch so that the high and the low beats follow the dictionary."""
    voiced = f0 > 55
    if voiced.sum() < 4:
        return f0
    base = float(np.exp(np.mean(np.log(f0[voiced]))))
    starts = np.maximum(np.cumsum([0] + count)[:-1] - EARLY, 0)  # the pitch must sit on the sound, not on the plan
    spans = {}
    for i, t in enumerate(tokens):
        if t["kind"] == "mora":
            a, b = starts[i + 1] * 2, (starts[i + 1] + count[i + 1]) * 2
            old = spans.get(t["beat"])
            spans[t["beat"]] = (old[0], b) if old else (a, b)
    xs, ys = [], []
    drop, last_word, fell = 0.0, None, False
    for k, b in enumerate(beats):
        a, z = spans[k]
        if b["word"] != last_word:
            if last_word is not None:
                drop += 1.3 if fell else 0.5
            fell, last_word = False, b["word"]
            first = True
        else:
            first = False
        if not first and beats[k - 1]["high"] and not b["high"]:
            fell = True
        level = 2.6 if b["high"] else (-3.4 if fell else -1.6)
        level -= min(drop, 3.5)
        last = k == len(beats) - 1
        if last and question:
            xs += [a, z]
            ys += [level, level + 6]
        else:
            xs.append((a + z) / 2)
            ys.append(level)
    x = np.arange(len(f0))
    want = np.interp(x, xs, ys)
    kernel = np.hanning(7)
    want = np.convolve(np.pad(want, 3, mode="edge"), kernel / kernel.sum(), mode="valid")
    out = f0.copy()
    target = base * 2 ** (want / 12)
    out[voiced] = np.exp(amount * np.log(target[voiced]) + (1 - amount) * np.log(f0[voiced]))
    return out


def english(text, british):
    from misaki import en, espeak

    text = phones.letter_names(text, british)

    key = "b" if british else "a"
    if key not in M.g2p:
        M.g2p[key] = en.G2P(trf=False, british=british, fallback=espeak.EspeakFallback(british=british), unk="")
    out, tokens = M.g2p[key](text)
    return out


def chinese(text, reading, words=None):
    """The sounds of a line of Chinese.

    A `reading` that goes with the list of words corrects a wrong guess, as in 还 and 得.
    """
    from misaki import zh
    from pypinyin import load_phrases_dict, load_single_dict
    from pypinyin.constants import PINYIN_DICT

    single = {}
    if "z" not in M.g2p:
        M.g2p["z"] = zh.ZHG2P(version="1.1", en_callable=lambda t: english(t, False))
    if isinstance(reading, str) and reading:
        words, reading = by_word(text, reading)
    if words and isinstance(reading, list) and len(words) == len(reading):
        from pypinyin import Style, pinyin

        for w, r in zip(words, reading, strict=False):
            parts = syllables(r.lower(), len(w))
            if parts and parts != [x[0] for x in pinyin(w, style=Style.TONE)]:
                if len(w) > 1:
                    load_phrases_dict({w: [[x] for x in parts]})
                else:
                    single[ord(w)] = parts[0]
    old = {c: PINYIN_DICT.get(c, "") for c in single}
    load_single_dict(single)
    try:
        return M.g2p["z"](text)[0]
    finally:
        load_single_dict(old)  # 啊 is á in one line and a in the next one


def signs_at(text, tokens, starts):
    """When does the voice say each Chinese sign? Each syllable ends with the number of its tone.

    None when there is not one syllable for each sign, as in 一点儿.
    """
    import re

    signs, out, first = re.findall("[\u4e00-\u9fff]", text), [], None
    for i, t in enumerate(tokens):
        if t["s"] in "12345":
            out.append([round(starts[(i if first is None else first) + 1], 3), round(starts[i + 2], 3)])
            first = None
        elif t["s"] in '/ .,!?;:…—“”"()':
            first = None
        elif first is None:
            first = i
    return [[c, *t] for c, t in zip(signs, out, strict=True)] if len(signs) == len(out) else None


def by_word(text, reading):
    """A reading of the whole line, as "nǐ hǎo, lǎobǎn", for each word of the line.

    Without a sure match, no reading.
    """
    import re

    import jieba

    def signs(t):
        return re.sub(r"[^\u4e00-\u9fff]", "", t)

    parts = [x for w in re.findall(r"[^\W\d_]+", reading.lower()) for x in every_syllable(w)]
    if len(parts) != len(signs(text)):
        return None, None
    words, out, at = [], [], 0
    for w in jieba.lcut(text):
        n = len(signs(w))
        if n and n == len(w):
            words.append(w)
            out.append(" ".join(parts[at : at + n]))
        at += n
    return words, out


def every_syllable(word):
    import unicodedata

    for n in range(1, len(word) + 1):
        parts = syllables(word, n) if n > 1 else None
        if parts:
            return parts
    return [unicodedata.normalize("NFC", word)]


def syllables(pinyin, count):
    """Cut háishi into hái and shi, when there is exactly one good way to cut it in `count` parts."""
    import re
    import unicodedata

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


def rests_of(tokens, starts):
    """Where nobody must speak: the last token before it, and in seconds (its end, the next sound or None)."""
    out, last = [], None
    for i, t in enumerate(tokens):
        if t["s"] in ".,!?;:…—。，！？、 " or t["kind"] in ("pause", "space"):
            continue
        if last is not None and any(q["s"] in ".,!?;:…—。，！？、" for q in tokens[last + 1 : i]):
            out.append((last, i))
        last = i
    if last is not None:
        out.append((last, None))
    late = [0.08 if tokens[a]["s"] in "ptkbdɡg" else 0.0 for a, _ in out]  # a stop opens a little later
    ends = [None if b is None else starts[b + 1] * FRAME / RATE for _, b in out]
    return [(a, (starts[a + 2] * FRAME / RATE + x, e)) for (a, _), x, e in zip(out, late, ends, strict=True)]


def quiet(audio, rests, low=-30.0, end=False):
    """Take away what the voice says in a rest. After a short line Kokoro often adds a click and a weak syllable.

    A rest starts at the first moment that is `low` dB below the loudest one. What comes after it is no part of a word.
    With `end` the voice also fades out after the last sound, because a weak murmur can follow: in 0.12 s after a vowel,
    and in 0.06 s after a consonant (`end` is "consonant"), where the Italian voices like to add a vowel.
    """
    step = RATE // 200
    n = len(audio) // step
    level = np.sqrt(np.mean(audio[: n * step].reshape(n, step) ** 2, axis=1))
    level = 20 * np.log10(level / max(level.max(), 1e-9) + 1e-9)
    gain = np.ones(len(audio))
    for a, b in rests:
        first, last = max(int(a * 200) - 4, 0), n if b is None else min(int(b * 200) + 4, n)
        low_ones = [k for k in range(first, last) if level[k] < low]
        if low_ones:
            i, j = low_ones[0] * step, len(audio) if b is None else (low_ones[-1] + 1) * step
            if j - i > 4 * step:
                gain[i:j] = 0
    fade = np.hanning(2 * step + 1)
    gain = np.convolve(gain, fade / fade.sum(), mode="same")
    if end and rests:
        stop, long = (0.03, 0.06) if end == "consonant" else (0.16, 0.12)
        gain *= np.clip((rests[-1][0] + stop - np.arange(len(audio)) / RATE) / long, 0, 1)
    return audio * gain


def speak(job):
    language, voice = job["language"], job["voice"]
    repo = {"v1.1-zh": V11, "latin": LATIN}.get(job.get("model"), V10)
    speed = float(job.get("speed") or 1)
    model = M.model(repo)
    tokens = beats = None
    words, question = [], False
    if language in phones.RULES:
        words, tokens, shown = constructed(job)
    elif language == "ja":
        words, tokens, shown, beats, question = japanese(job)
    elif language == "zh":
        shown = chinese(job["text"], job.get("reading"), job.get("words"))
    elif language in spelling.VOICE:
        shown = spelling.sounds(job.get("reading") or job["text"], language)
    else:
        shown = english(job.get("reading") or job["text"], voice.startswith("b"))
        if job.get("ipa"):
            shown = job["ipa"]
    if tokens is None:
        tokens = [dict(s=c, kind="any", word=-1) for c in shown]
    if repo == LATIN:
        tokens = [t for t in tokens if t["s"] != "ˈ"]
        broad = {"ɪ": "i", "ʊ": "u", "ɛ": "e", "ɔ": "o"}
        for t in tokens:
            t["s"] = broad.get(t["s"], t["s"])
    tokens = [t for t in tokens if t["s"] in model.vocab]
    ids = torch.LongTensor([[0, *[model.vocab[t["s"]] for t in tokens], 0]])
    pack = M.pack(repo, voice)
    # Another row of the voice gives another take. Short lines sound better with the row of a longer line.
    row = [0, 12, 30, 60][int(job.get("take") or 0) % 4]
    n = min(max(len(tokens) - 1, 24 if len(tokens) < 24 else 0) + row, pack.shape[0] - 1)
    ref = pack[n].reshape(1, 256)
    with torch.no_grad():
        size = torch.LongTensor([ids.shape[1]])
        mask = torch.zeros((1, ids.shape[1]), dtype=torch.bool)
        hidden = model.bert_encoder(model.bert(ids, attention_mask=(~mask).int())).transpose(-1, -2)
        s = ref[:, 128:]
        d = model.predictor.text_encoder(hidden, s, size, mask)
        x, _ = model.predictor.lstm(d)
        length = (torch.sigmoid(model.predictor.duration_proj(x)).sum(axis=-1) / speed).squeeze(0).numpy()
        inner = length[1:-1].copy()
        if language in phones.RULES and not job.get("free"):
            inner = shape(tokens, inner, speed, language)
        gap = float(job.get("gap") or 0)
        for i, t in enumerate(tokens):
            if gap and t["s"] == " " and (i == 0 or tokens[i - 1]["kind"] != "pause"):
                inner[i] = max(inner[i], gap)
        count = frames([max(length[0], 6), *inner, max(length[-1], 8)])
        which = torch.repeat_interleave(torch.arange(ids.shape[1]), torch.LongTensor(count))
        align = torch.zeros((1, ids.shape[1], which.shape[0]))
        align[0, which, torch.arange(which.shape[0])] = 1
        f0, energy = model.predictor.F0Ntrain(d.transpose(-1, -2) @ align, s)
        if beats and not job.get("free"):
            f = japanese_pitch(f0.squeeze(0).numpy().astype(float), tokens, count, beats, question)
            f0 = torch.from_numpy(f.astype(np.float32)).unsqueeze(0)
        text = model.text_encoder(ids, size, mask) @ align
        audio = model.decoder(text, f0, energy, ref[:, :128]).squeeze().numpy()
    answer = dict(ok=True, phones=shown, rate=RATE, seconds=round(len(audio) / RATE, 3))
    starts = np.maximum(np.cumsum([0] + count) - EARLY, 0)
    sounds = [t.get("of") or t["kind"] for t in tokens if t["kind"] not in ("pause", "space", "mark")]
    end = language in phones.RULES and sounds and sounds[-1]
    rests = rests_of(tokens, starts)
    if language in phones.RULES:
        parts = [
            (tokens[i]["s"], starts[i + 1] * FRAME / RATE, end, after)
            for i, (end, after) in rests
            if tokens[i]["s"] in sound.STOPS | sound.HISSES
        ]
        audio = sound.no_vowel_after(audio, RATE, parts)
    audio = quiet(audio, [r for _, r in rests], end=end).astype(np.float32)
    soundfile.write(job["out"], audio, RATE, subtype="FLOAT")
    if words:
        times = []
        for k, w in enumerate(words):
            mine = [i + 1 for i, t in enumerate(tokens) if t["word"] == k]
            if mine:
                name = w.text if hasattr(w, "text") else w["text"]
                times.append(
                    [name, round(starts[mine[0]] * FRAME / RATE, 3), round(starts[mine[-1] + 1] * FRAME / RATE, 3)]
                )
        answer["words"] = times
        answer["sounds"] = [
            [
                t["s"],
                t["kind"],
                round(float(starts[i + 1]) * FRAME / RATE, 3),
                round(float(starts[i + 2]) * FRAME / RATE, 3),
                bool(t.get("long")),
                t["word"],
                t.get("beat", -1),
            ]
            for i, t in enumerate(tokens)
        ]
    if beats:
        answer["beats"] = beats
    if language == "zh":
        answer["signs"] = signs_at(job["text"], tokens, [float(s) * FRAME / RATE for s in starts])
    return answer


def main():
    keep, sys.stdout = sys.stdout, sys.stderr
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            answer = speak(json.loads(line))
        except Exception as e:  # one bad line must not stop a long run
            answer = dict(ok=False, error=f"{type(e).__name__}: {e}")
        print(json.dumps(answer, ensure_ascii=False), file=keep, flush=True)


if __name__ == "__main__":
    main()
