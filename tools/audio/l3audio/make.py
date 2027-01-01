"""Make the clips of a file of lines, and one record for each line."""

import datetime
import hashlib
import json
import os
import pathlib
import subprocess
import tempfile

from . import ear as hearing
from . import measure, phones, pitch, sound, spelling

VERSION = "5"
HOME = pathlib.Path(__file__).resolve().parents[1]
HEARS = {"vi", "en", "zh", "ja", *spelling.VOICE}  # the languages in which Whisper is a fair judge here
TAKES = int(os.environ.get("L3_TAKES", "4"))

# The pace that a natural clip must not go over: letters for each second of speech (for zh characters, for ja beats).
FASTEST = {"vi": 13.0, "en": 15.0, "zh": 4.6, "ja": 7.5, "la": 13.0, "eo": 13.0, "sjn": 13.0}
FASTEST |= {"es": 14.0, "pt": 14.0, "fr": 14.0, "it": 14.0, "de": 14.0, "hi": 10.0, "ko": 5.5}
SLOW = {k: 0.80 if k == "vi" else 0.78 for k in FASTEST}
# Whisper looks at a piece of 30 s, also for a clip of 2 s. So it first hears about ten lines in one look. A line with
# fewer units than this gets its own look, because the other lines would help Whisper to guess it.
TOGETHER = {"zh": 4, "ja": 6, "ko": 6}  # 3 for the languages with words
SURE = 8  # with fewer sounds than this, two wrong ones say little about the voice: the record says "unsure"
REST, LONGEST = 0.8, 28.0  # seconds between two lines of a look, and the length of a look
NOTE = "Synthetic voice. A program checked it. No person has listened to it for this record."


def registry(path=None):
    return json.loads(pathlib.Path(path or HOME / "voices.json").read_text())


class Engines:
    """The engines run in their own environments and stay open for the whole file."""

    def __init__(self, table):
        self.table, self.open = table, {}

    def say(self, name, job):
        e = self.table[name]
        key = (e["venv"], e["worker"])
        if key not in self.open:
            env = dict(
                os.environ,
                HF_HOME=os.environ.get("HF_HOME", str(HOME / "hf")),
                HF_HUB_DISABLE_TELEMETRY="1",
                OMP_NUM_THREADS=os.environ.get("L3_THREADS", "3"),
                OMP_WAIT_POLICY="PASSIVE",
                TOKENIZERS_PARALLELISM="false",
            )
            env.setdefault("HF_HUB_OFFLINE", "1")
            log = open(HOME / "log" / f"{e['venv']}-{e['worker']}.err", "a")
            self.open[key] = subprocess.Popen(
                [str(HOME / "venv" / e["venv"] / "bin/python"), str(HOME / "l3audio/workers" / e["worker"])],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=log,
                text=True,
                env=env,
            )
        p = self.open[key]
        p.stdin.write(json.dumps({**job, "model": e.get("model")}, ensure_ascii=False) + "\n")
        p.stdin.flush()
        line = p.stdout.readline()
        if not line:
            del self.open[key]
            raise RuntimeError(f"the engine {name} stopped; see log/{e['venv']}-{e['worker']}.err")
        answer = json.loads(line)
        if not answer["ok"]:
            raise RuntimeError(f"{name}: {answer['error']}")
        return answer

    def close(self):
        for p in self.open.values():
            p.stdin.close()
            p.wait()


def spoken(line):
    """The words that the voice says. For Japanese and Chinese the text stays and the reading only corrects it."""
    r = line.get("reading")
    text = r if isinstance(r, str) and line["language"] not in ("ja", "zh") else line["text"]
    return spelling.tidy(text) if line["language"] in spelling.VOICE else text


def pace(text, language, seconds):
    letters = [c for c in text if c.isalnum()]
    if language == "ja":
        import pyopenjtalk

        n = sum(1 for c in pyopenjtalk.g2p(text, kana=True) if "ァ" <= c <= "ー" and c not in "ャュョァィゥェォ")
    else:
        n = len(letters)
    return n / max(seconds, 0.05)


def key_of(line, voice, engine):
    parts = [
        VERSION,
        engine["version"],
        engine.get("revision", ""),
        json.dumps(voice, sort_keys=True),
        SLOW[line["language"]],
    ]
    parts += [line.get(k) for k in ("text", "reading", "ipa", "words")]
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def groups(things, seconds, longest=LONGEST):
    """Put things into groups that are not longer than one look of Whisper."""
    group, size = [], 0.0
    for t in things:
        if group and size + seconds(t) > longest:
            yield group
            group, size = [], 0.0
        group.append(t)
        size += seconds(t)
    if group:
        yield group


def digest(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


class Maker:
    def __init__(self, out, voices=None, takes=TAKES, slow=True, target=-16.0):
        self.reg = registry(voices)
        self.engines = Engines({**self.reg["engines"], **self.reg.get("listeners", {})})
        self.out, self.takes, self.slow, self.target = pathlib.Path(out), takes, slow, target
        self.ear = None
        self.ahead = {}

    def voice_of(self, line):
        name = line.get("voice") or self.reg["cast"].get(line["language"], {}).get(line.get("speaker"))
        if not name:
            choices = [k for k, v in self.reg["voices"].items() if v["language"] == line["language"]]
            if not choices:
                raise KeyError(f"no voice for {line['language']}")
            name = choices[0]
        return name, self.reg["voices"][name]

    def listen(self, x, line):
        if line["language"] not in HEARS:
            return self.listen_to_sounds(x, line), []
        self.ear = self.ear or hearing.open_ear()
        text, language = spoken(line), line["language"]
        heard, pieces = self.ear.listen(x, language, text)
        if hearing.error(text, heard, language) > 0:  # look again with a longer window before the voice gets the blame
            second, more = self.ear.listen(x, language, text, whole=True)
            if hearing.error(text, second, language) <= hearing.error(text, heard, language):
                heard, pieces = second, more
        self.chosen = None
        options = hearing.rivals(text, language) if hearing.error(text, heard, language) > 0 else []
        if len(options) > 1:
            # Whisper writes a single short word without a context badly: "em" becomes the letter M, "cô" becomes the
            # English "go".
            # So ask it which one of the words with other tones it is. A word that it heard counts too if it is
            # written as Vietnamese.
            other = hearing.plain(heard)
            if (
                other
                and " " not in other
                and other not in options
                and len(other) > 1
                and hearing.unicodedata.normalize("NFD", other) != other
            ):
                options.append(other)
            self.chosen = self.ear.choose(language, options)
        return heard, pieces

    def listen_to_sounds(self, x, line):
        with tempfile.TemporaryDirectory() as d:
            clip = str(pathlib.Path(d) / "clip.wav")
            sound.write_wav(clip, x)
            return self.engines.say("sounds", dict(clip=clip))["phones"]

    def job(self, line):
        """What an engine must know about a line."""
        return {f: line[f] for f in ("language", "text", "reading", "ipa", "words", "say_reading") if line.get(f)}

    def raw(self, line, voice, k, speed, gap=0.0):
        """The sound of one take with clean ends, before anybody listens to it."""
        with tempfile.TemporaryDirectory() as d:
            raw = str(pathlib.Path(d) / "raw.wav")
            more = dict(voice=voice["voice"], take=k, speed=speed, gap=gap, out=raw)
            answer = self.engines.say(voice["engine"], {**self.job(line), **more})
            if answer.get("end"):
                return None  # the engine has no more takes of this line
            x = sound.read(raw)
        x, cut, ends = sound.frame(x)
        off = pitch.register(x, spoken(line), line["language"], voice.get("pitch"))
        tone = None
        if line["language"] == "zh" and voice.get("pitch") and len(spelling.signs(line["text"])) == 1:
            tone = measure.tone_alone(x, line, voice["pitch"])
            off = 0.0 if tone else 4.0  # a high first tone is not a wrong voice, but a wrong tone is a wrong word
        return dict(x=x, cut=cut, ends=ends, answer=answer, off=off, take=k, tone=tone)

    def take(self, line, raw, looked=None):
        """One take: the sound, the times, and what the engine and Whisper say about it."""
        x, cut, ends, answer, k = (raw[f] for f in ("x", "cut", "ends", "answer", "take"))
        a, b = sound.speech(x)
        self.chosen = None
        heard, pieces = looked or self.listen(x, line)
        got = dict(x=x, take=k, off=raw["off"], phones=answer.get("phones"), ends=ends, heard=heard, speech=(a, b))
        got["look"] = "together" if looked else "alone"
        if line["language"] in phones.RULES:
            wrong, n = hearing.sound_error(answer["phones"], heard)
            got["sound_error"] = round(wrong / max(n, 1), 3)
            got["error"] = 0.0 if wrong <= max(1, 0.25 * n) else got["sound_error"]
            if got["error"] and wrong == 2 and n < SURE:
                got.update(error=0.0, unsure=True)
        else:
            text = spoken(line)
            got["error"] = round(hearing.error(text, heard, line["language"]), 3)
            if self.chosen:
                share = self.chosen[hearing.plain(text)]
                got["choice"] = {w: round(p, 3) for w, p in self.chosen.items()}
                got["error"] = round(
                    min(got["error"], 1 - share if share < max(self.chosen.values()) else 0.1 * (1 - share)), 3
                )
            if raw.get("tone") is not None:
                # Whisper writes a single syllable with any sign of this sound, so the pitch decides about the tone.
                same = hearing.without_tone(text) == hearing.without_tone(heard)
                got["error"] = (0.0 if same else 1.0) + (0.0 if raw["tone"] else 0.5)
            if answer.get("signs"):  # the engine knows the times of its syllables better than Whisper
                pieces = [(c, s - cut, e - cut) for c, s, e in answer["signs"]]
            got["words"] = hearing.words_of(text, pieces, line["language"], line.get("words"), (a, b))
        if line["language"] in phones.RULES:
            got["words"] = [
                [w, round(max(s - cut, a if i == 0 else 0), 3), round(min(e - cut, len(x) / sound.RATE), 3)]
                for i, (w, s, e) in enumerate(answer.get("words") or [])
            ]
        if answer.get("sounds"):
            got["sounds"] = [
                [s, kind, round(p - cut, 3), round(q - cut, 3), *more] for s, kind, p, q, *more in answer["sounds"]
            ]
            got["beats"] = answer.get("beats")
        got["pace"] = round(pace(spoken(line), line["language"], b - a), 2)
        return got

    def best(self, line, voice, speed, gap=0.0):
        """Up to four takes. Stop at the first good one, or keep the best one."""
        ready = self.ahead.pop((key_of(line, voice, self.reg["engines"][voice["engine"]]), speed, gap), None)
        if ready:
            return ready
        fastest = FASTEST[line["language"]] * 1.12
        choice, kept = None, 0
        own = self.reg["engines"][voice["engine"]]["own_pace"]
        takes = self.takes
        dice = voice.get("pitch") and not own  # this engine says a line in another way each time
        aside = []
        for k in range(takes * 3 if dice else takes):
            raw = self.raw(line, voice, k, speed, gap)
            if raw is None:
                break
            if raw["off"] > 0:  # not the usual pitch of this voice: do not spend the time of Whisper on it
                aside.append(raw)
                continue
            before = choice
            choice, kept = self.better(choice, line, raw, fastest, own, gap), kept + 1
            if choice["score"] < 0.02 or kept == takes or (own and before is choice):
                break  # the takes of an engine that is not random differ little: stop when one more does not help
        if choice is None:
            for raw in sorted(aside, key=lambda r: r["off"])[:2]:
                choice, kept = self.better(choice, line, raw, fastest, own, gap), kept + 1
        if choice is None:
            raise RuntimeError(f"{voice['engine']} has no sound for {line['text']!r}")
        choice["takes"] = kept
        return choice

    def design(self, voice):
        """Make the sample of a voice from its description in words, one time. No person spoke it."""
        if voice.get("design") and not (HOME / "voices" / voice["voice"]).exists():
            (HOME / "voices").mkdir(exist_ok=True)
            job = dict(voice["design"], language=voice["language"], out=str(HOME / "voices" / voice["voice"]))
            self.engines.say(voice["engine"], job)

    def better(self, choice, line, raw, fastest, own, gap, looked=None):
        """The better one of two takes: the best one until now, and a new one."""
        t = self.take(line, raw, looked)
        fast = max(0.0, t["pace"] / fastest - 1) if not own else 0.0
        drag = max(0.0, 0.25 - t["pace"] / FASTEST[line["language"]]) if gap == 0 else 0.0
        t["score"] = t["error"] + 0.5 * fast + drag + (0.5 if max(t["ends"]) > -12 else 0) + 0.1 * t["off"]
        return t if choice is None or t["score"] < choice["score"] - 1e-6 else choice

    def ready(self, line):
        if line["language"] == "ja" and self.reading(line) is False:
            return dict(line, say_reading=True)  # the engine reads the signs in another way, so it gets the kana
        return line

    def made(self, line, key):
        """The record of a clip that is there already."""
        folder = self.out / line["language"]
        record = folder / f"{line['id']}.json"
        if record.exists():
            old = json.loads(record.read_text())
            files = [folder / c[f] for c in old.get("clips", {}).values() for f in ("wav", "m4a")]
            if old.get("key") == key and all(f.exists() for f in files):
                return old
        return None

    def batch(self, lines):
        """Some engines say many lines in the time of one line. They get the lines that are not there yet."""
        jobs = {}
        for line in lines:
            _, voice = self.voice_of(line)
            engine = self.reg["engines"][voice["engine"]]
            if engine.get("batch") and not self.made(line, key_of(line, voice, engine)):
                jobs.setdefault(voice["engine"], []).append(dict(self.job(line), voice=voice["voice"], take=0))
        for name, some in jobs.items():
            size = self.reg["engines"][name]["batch"]
            some.sort(key=lambda j: len(j["text"]))  # lines of the same length, because the longest one sets the time
            for i in range(0, len(some), size):
                self.engines.say(name, dict(many=some[i : i + size]))

    def look_ahead(self, lines):
        """Make the first take of many lines, and let Whisper hear about ten of them in one look.

        A line without any mistake is ready. `make` gives each other line its own look and more takes. This saves most
        of the time, because one look costs the same for one line and for ten lines.
        """
        self.batch(lines)
        todo = {}
        for line in map(self.ready, lines):
            if line["language"] not in HEARS:
                continue
            _, voice = self.voice_of(line)
            engine = self.reg["engines"][voice["engine"]]
            key, least = key_of(line, voice, engine), TOGETHER.get(line["language"], 3)
            if len(hearing.units(spoken(line), line["language"])) >= least and not self.made(line, key):
                todo[key] = line, voice, engine["own_pace"]
        for slow in (False, True) if self.slow else (False,):
            clips = {}
            for key, (line, voice, own) in todo.items():
                base = float(voice.get("speed", 1.0))
                speed, gap = (base * SLOW[line["language"]], 4.0) if slow else (base, 0.0)
                if slow and (not own or (key, base, 0.0) not in self.ahead):
                    continue
                self.design(voice)
                for k in range(3 if voice.get("pitch") and not own else 1):
                    raw = self.raw(line, voice, k, speed, gap)
                    if raw is None:
                        break
                    if not raw["off"]:
                        clips.setdefault(line["language"], []).append((key, line, voice, own, speed, gap, raw))
                        break
            for language, some in clips.items():
                for group in groups(some, lambda c: len(c[-1]["x"]) / sound.RATE + REST):
                    self.look_together(language, group)

    def try_ahead(self, lines):
        """An error of one line must not stop the others. `make` meets it again and reports it."""
        try:
            self.look_ahead(lines)
        except (RuntimeError, KeyError) as e:
            print(f"no look ahead: {e}", flush=True)

    def look_together(self, language, group):
        import numpy as np

        quiet = np.zeros(int(REST * sound.RATE))
        x = np.concatenate([part for c in group for part in (c[-1]["x"], quiet)])
        texts = [spoken(c[1]) for c in group]
        self.ear = self.ear or hearing.open_ear()
        heard, pieces = self.ear.listen(x, language, ("" if language in ("zh", "ja") else " ").join(texts))
        wrong = hearing.by_line(texts, heard, language)
        at = 0.0
        for c, text, bad, mine in zip(group, texts, wrong, hearing.cut_pieces(texts, pieces), strict=True):
            key, line, voice, own, speed, gap, raw = c
            seconds = len(raw["x"]) / sound.RATE
            inside = mine and mine[0][2] > at - 0.3 and mine[-1][1] < at + seconds + 0.3
            if not bad and inside:
                mine = [(p, a - at, b - at) for p, a, b in mine]
                t = self.better(None, line, raw, FASTEST[language] * 1.12, own, gap, looked=(text, mine))
                if t["score"] < 0.02:
                    self.ahead[key, speed, gap] = dict(t, takes=1)
            at += seconds + REST

    def make(self, line):
        language = line["language"]
        line = self.ready(line)
        name, voice = self.voice_of(line)
        engine = self.reg["engines"][voice["engine"]]
        key = key_of(line, voice, engine)
        folder = self.out / language
        record = folder / f"{line['id']}.json"
        old = self.made(line, key)
        if old:
            return old, False
        self.design(voice)
        base = float(voice.get("speed", 1.0))
        t = self.best(line, voice, base)
        if t["pace"] > FASTEST[language]:
            if engine["own_pace"]:
                t = self.best(line, voice, base * max(FASTEST[language] / t["pace"], 0.75))
            else:
                self.slower(t, max(FASTEST[language] / t["pace"], 0.78))
        clips = {"natural": t}
        if self.slow:
            if engine["own_pace"]:
                clips["slow"] = self.best(line, voice, base * SLOW[language], gap=4.0)
                clips["slow"]["method"] = "engine"

                # The engine must really be slower, and it must still be right.
                def long(c):
                    return c["speech"][1] - c["speech"][0]

                if long(clips["slow"]) < 1.12 * long(t) or clips["slow"]["error"] > t["error"] + 0.05:
                    clips["slow"] = self.stretched(line, t)
            else:
                clips["slow"] = self.stretched(line, t)
        folder.mkdir(parents=True, exist_ok=True)
        shown = {}
        for kind, c in clips.items():
            y = sound.master(c["x"], self.target, measure=sound.voice_loudness)
            stem = line["id"] + ("" if kind == "natural" else ".slow")
            wav, m4a = folder / f"{stem}.wav", folder / f"{stem}.m4a"
            sound.write_wav(wav, y)
            sound.write_m4a(wav, m4a)
            y = sound.read(wav)
            a, b = sound.speech(y)
            shown[kind] = dict(
                wav=wav.name,
                m4a=m4a.name,
                seconds=round(len(y) / sound.RATE, 3),
                speech=[round(a, 3), round(b, 3)],
                lufs=round(sound.voice_loudness(y), 2),
                true_peak=round(sound.true_peak(y), 2),
                pace=round(pace(spoken(line), language, b - a), 2),
                method=c.get("method", "engine"),
                take=c["take"],
                takes=c.get("takes", 1),
                words=c["words"],
                sha256=dict(wav=digest(wav), m4a=digest(m4a)),
            )
            if c.get("sounds"):
                shown[kind]["sounds"] = c["sounds"]
            if c["heard"] is not None:
                shown[kind].update(heard=c["heard"], error=c["error"], look=c["look"])
                if "sound_error" in c:
                    shown[kind]["sound_error"] = c["sound_error"]
                if c.get("choice"):
                    shown[kind]["choice"] = c["choice"]
            shown[kind]["checks"] = self.checks(line, c, shown[kind])
        result = dict(
            id=line["id"],
            key=key,
            tool=f"l3audio {VERSION}",
            language=language,
            speaker=line.get("speaker"),
            text=line["text"],
            reading=line.get("reading"),
            ipa=line.get("ipa") or (t["phones"] if language in phones.RULES else None),
            phones=t["phones"],
            kind="synthetic",
            engine=dict(
                name=engine["name"], version=engine["version"], source=engine["source"], revision=engine.get("revision")
            ),
            voice=dict(id=name, name=voice["voice"], sex=voice["sex"], variety=voice.get("variety")),
            licence=dict(engine["licence"], audio="CC-BY-SA-4.0"),
            credit=voice.get("credit"),
            made=datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            recogniser=os.path.basename(hearing.EAR)
            if language in HEARS
            else self.reg.get("listeners", {}).get("sounds", {}).get("name"),
            listener=None,
            note=NOTE,
            clips=shown,
        )
        if t.get("beats"):
            result["beats"] = t["beats"]
        part = record.with_suffix(".part")
        part.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n")
        os.replace(part, record)
        return result, True

    def slower(self, t, tempo):
        n = len(t["x"])
        t["x"] = sound.stretch(t["x"], tempo)
        f = len(t["x"]) / n
        t["words"] = [[w, round(a * f, 3), round(b * f, 3)] for w, a, b in t["words"]]
        t["speech"] = tuple(v * f for v in t["speech"])
        t["pace"] = round(t["pace"] / f, 2)

    def stretched(self, line, t):
        """The slow clip from the natural clip: 80 percent of the pace, and longer rests where the voice already
        rests.
        """
        c = dict(t, method="stretch")
        c["x"] = sound.stretch(t["x"], SLOW[line["language"]])
        f = len(c["x"]) / len(t["x"])
        words = [[w, a * f, b * f] for w, a, b in t["words"]]
        text = spoken(line)
        rest, at = [], 0
        for w, _, _ in words:
            i = text.find(w, at)
            at = i + len(w) if i >= 0 else at
            rest.append(
                0.22
                if text[at : at + 1] and text[at] in ",;:、，"
                else 0.3
                if text[at : at + 1] and text[at] in ".?!。？！"
                else 0.0
            )
        c["x"], c["words"] = sound.pauses(c["x"], words, lambda k: rest[k])
        c.pop("sounds", None)
        c.pop("beats", None)
        return c

    def checks(self, line, take, clip):
        def ok(good):
            return "pass" if good else "fail"

        words = clip["words"]
        out = dict(
            # One short word with a high peak stays a little softer. A hard limiter would make it ugly.
            loudness=ok(
                abs(clip["lufs"] - self.target) <= (0.7 if clip["speech"][1] - clip["speech"][0] >= 1.0 else 2.5)
            ),
            peak=ok(clip["true_peak"] <= -0.95),
            silence=ok(0.03 <= clip["speech"][0] <= 0.4 and 0.05 <= clip["seconds"] - clip["speech"][1] <= 0.6),
            ends=ok(max(take["ends"]) < -12),
            pace=ok(clip["pace"] <= FASTEST[line["language"]] * 1.12),
            words=ok(
                bool(words)
                and all(a <= b for _, a, b in words)
                and all(p[2] <= q[1] + 0.001 for p, q in zip(words, words[1:], strict=False))
            ),
            recognised="not run"
            if take["heard"] is None
            else "unsure"
            if take.get("unsure")
            else ok(take["error"] <= 0.15),
        )
        if self.voice_of(line)[1].get("pitch"):
            out["register"] = ok(take["off"] <= 1.0)
        seen = self.reading(line)
        if seen is not None:
            out["reading"] = ok(seen)
        return out

    def reading(self, line):
        """Japanese and Chinese: does the engine read the signs as the lesson writes them?"""
        want = line.get("reading")
        if not want or line["language"] not in ("ja", "zh"):
            return None
        flat = "".join(want) if isinstance(want, list) else want
        if line.get("say_reading"):
            return True
        if line["language"] == "ja":
            return hearing.units(flat, "ja") == hearing.units(line["text"], "ja")
        import re

        from pypinyin import Style, lazy_pinyin

        # With one syllable for each sign, the engine follows the reading. Without, it reads the signs itself.
        if len(spelling.parts_of(flat)) == len(spelling.signs(line["text"])):
            return True
        said = "".join(lazy_pinyin(re.sub(r"\W", "", line["text"]), style=Style.TONE))
        return said.lower() == re.sub(r"[\W\d]", "", flat).lower()

    def close(self):
        self.engines.close()


def lines_of(path):
    out = []
    for n, row in enumerate(pathlib.Path(path).read_text().splitlines(), 1):
        if row.strip():
            line = json.loads(row)
            missing = [f for f in ("id", "language", "text") if not line.get(f)]
            if missing:
                raise ValueError(f"line {n}: no {', '.join(missing)}")
            out.append(line)
    return out
