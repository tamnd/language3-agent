"""Clips of speech for a unit: list them, make them with an engine, check each clip, and write one record for each.

This file has no engine and no recogniser. Both are commands of the person who runs it, with one line of JSON for each
clip. The README describes them. The limits of the checks are in voice.json, and each has a reason.
"""

import dataclasses
import datetime
import hashlib
import json
import pathlib
import shlex
import shutil
import subprocess
import tempfile
import unicodedata

import jsonschema
import yaml

from .data import load
from .pack import RECORDS, listed
from .sound import SoundError, measure
from .text import Rules

HERE = pathlib.Path(__file__).parent
LIMITS = json.loads((HERE / "voice.json").read_text(encoding="utf-8"))
SPEAKER = json.loads((HERE / "speaker.json").read_text(encoding="utf-8"))
CHECKS = ("length", "silence", "loudness", "ends", "recognised")
PASS, FAIL, NOT_RUN = "pass", "fail", "not run"


class VoiceError(ValueError):
    pass


@dataclasses.dataclass(frozen=True)
class Line:
    """A word or a sentence of a unit that needs a clip."""

    id: str
    text: str
    readings: dict      # each reading as a list with one text for each word
    same: tuple         # other ways to write the same speech

    @property
    def letters(self):
        """The letters of the longest way to write the text, as `cha` in pinyin for one character."""
        return max(letters("".join(x)) for x in (self.text, *self.readings.values()))

    @property
    def clear(self):
        """The text is long enough for a recogniser: it is often wrong about one short word alone."""
        return self.letters >= limit("recognised_from")


def limit(name):
    return LIMITS[name]["value"]


def lines(courses, language, unit, variety=None):
    """What a voice says in a unit: the words, and then the sentences. `lhb check` lets a word be in one unit only."""
    data, out = courses.languages[language]["units"][unit].data, []
    for x in (*data["words"], *data["sentences"]):
        other = x.get("varieties", {}).get(variety)
        if other and other != x["text"]:
            out.append(Line(x["id"], other, {}, ()))
            continue
        readings = {k: [v] if isinstance(v, str) else v for k, v in x.get("readings", {}).items()}
        out.append(Line(x["id"], x["text"], readings, tuple(filter(None, [x.get("traditional")]))))
    return out


def speaker(path, courses, language):
    """The file that describes a voice."""
    try:
        # A date in YAML becomes a text again.
        found = json.loads(json.dumps(load(path), default=str))
        jsonschema.validate(found, SPEAKER)
    except FileNotFoundError:
        raise VoiceError(f"the file {path} does not exist") from None
    except yaml.YAMLError as e:
        raise VoiceError(f"{path}: {' '.join(str(e).split())}") from None
    except jsonschema.ValidationError as e:
        place = "/".join(map(str, e.absolute_path)) or "the file"
        raise VoiceError(f"{path}: {place}: {e.message[:200]}") from None
    if found["lang"] != language:
        raise VoiceError(f"{path}: the voice speaks `{found['lang']}`, and the unit is in `{language}`")
    known = courses.languages[language]["files"]["language"].data.get("varieties", {})
    if found.get("variety") not in (None, *known):
        raise VoiceError(f"{path}: `{found['variety']}` is not a variety in language.yaml "
                         f"({', '.join(known) or 'it has none'})")
    return found


def run(command, requests, what):
    """Run an outside program one time, with one line of JSON for each clip. It gives the text that it prints."""
    text = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in requests)
    try:
        done = subprocess.run(shlex.split(command), input=text, stdout=subprocess.PIPE, encoding="utf-8")
    except (OSError, ValueError, IndexError) as e:
        raise VoiceError(f"the {what} did not start: {e}") from None
    if done.returncode:
        raise VoiceError(f"the {what} ended with the status {done.returncode}")
    return done.stdout


def recognise(command, language, paths):
    """What the recogniser hears, as {path: (text, name of the program)}."""
    if not paths:
        return {}
    out = {}
    for row in run(command, [{"file": str(p), "lang": language} for p in paths], "recogniser").splitlines():
        if not row.strip():
            continue
        try:
            answer = json.loads(row)
            values = answer["file"], answer["text"], answer["engine"]
        except (ValueError, KeyError, TypeError):
            values = ()
        if len(values) != 3 or not all(isinstance(x, str) for x in values) or not values[2]:
            raise VoiceError("the recogniser must print only lines of JSON with `file`, `text` and `engine`, "
                             f"and it printed: {row[:100]}")
        out[values[0]] = values[1:]
    return out


def letters(text):
    """How many letters a text has. A digit counts as the letters of its name, and an ideograph as its reading."""
    count = 0
    for c in unicodedata.normalize("NFD", text):
        kind = unicodedata.category(c)[0]
        if kind == "N":
            count += limit("letters_in_a_digit")
        elif kind == "L":
            count += limit("letters_in_an_ideograph") if "IDEOGRAPH" in unicodedata.name(c, "") else 1
    return count


def distance(a, b):
    """How many letters a person must add, remove or change to make `b` from `a`."""
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        last, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            last, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, last + (x != y))
    return row[-1]


def error_rate(rules, line, heard):
    """The part of the letters that is different, from 0 to 1, for the way to write the text that is the nearest."""
    def plain(text):
        return rules.bare(rules.normal(text))

    ways = [line.text, *line.same, *("".join(words) for words in line.readings.values())]
    rates = []
    for way in filter(None, map(plain, ways)):
        rates.append(distance(way, plain(heard)) / max(len(way), len(plain(heard))))
    return min(rates, default=1.0)


def examine(path, line, rules, heard=None):
    """The result of each check, and one sentence for each fault."""
    results, faults = dict.fromkeys(CHECKS, NOT_RUN), []

    def result(name, *problems):
        problems = [text for bad, text in problems if bad]
        results[name] = FAIL if problems else PASS
        faults.extend(f"{name}: {text}" for text in problems)

    try:
        s = measure(path, limit("silent"), limit("longest"))
    except SoundError as e:
        # A file that cannot be measured passes no check.
        return {**results, "length": FAIL}, [f"length: {e}"]
    count = line.letters
    # The frames of a clip are not exactly 0.01 s, so compare the numbers that the message shows.
    speech, low, high = (round(x, 2) for x in (
        s.speech, count * limit("shortest_letter"), limit("longest_start") + count * limit("longest_letter")))
    result("length", (not low <= speech <= high,
                      f"the speech has {speech:.2f} s, and {count} letters need {low:.2f} to {high:.2f} s"))
    quiet = (("before", s.before, "before"), ("after", s.after, "after"), ("gap", s.gap, "inside"))
    result("silence", (not s.speech, "the clip has no sound"),
           *((value > limit(name), f"{value:.2f} s of silence {where} the speech, and the limit is {limit(name)} s")
             for name, value, where in quiet))
    result("loudness",
           (s.level < limit("quietest"), f"the level is {s.level:.1f} dB, and the lowest is {limit('quietest')} dB"),
           (s.level > limit("loudest"), f"the level is {s.level:.1f} dB, and the highest is {limit('loudest')} dB"),
           (s.flat > limit("flat"), f"the sound is clipped: {s.flat} samples in a row stay at the highest value"))
    result("ends", *((value > limit("end"), f"the clip {what} in the middle of a sound ({value:.0f} dB)")
                     for value, what in ((s.first, "starts"), (s.last, "ends"))))
    if heard is not None and line.clear:
        rate = error_rate(rules, line, heard)
        result("recognised", (rate > limit("wrong_letters"),
                              f"the recogniser heard \"{heard}\", and {rate:.0%} of the letters are different"))
    return results, faults


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, records):
    text = yaml.safe_dump(records, allow_unicode=True, sort_keys=False, width=float("inf"))
    note = "# `lhb voice` writes this file. Only `listener` is yours: the name of a person who heard the clip.\n"
    path.write_text(note + text, encoding="utf-8")


@dataclasses.dataclass
class Report:
    clips: int = 0
    made: int = 0
    faults: list = dataclasses.field(default_factory=list)      # what a person must repair
    notes: list = dataclasses.field(default_factory=list)       # what a person has heard and accepted
    results: list = dataclasses.field(default_factory=list)     # the checks of each clip


def current(record, sha, line, voice):
    """The record still describes this file, this text and this voice."""
    return (record is not None and (record["sha256"], record["text"]) == (sha, line.text)
            and record.get("engine") == voice.get("engine"))


def failed(record):
    return FAIL in record.get("checks", {}).values() and not record.get("listener")


def voice_unit(courses, language, unit, voice, out, engine=None, recogniser=None, today=None):
    """Make the clips that are missing or old, check all clips of the voice, and write the records."""
    folder, name = out / language / unit, voice["id"]
    old = {r["id"]: r for r in listed(folder)[1]} if (folder / RECORDS).exists() else {}
    needed = {f"{x.id}-{name}": x for x in lines(courses, language, unit, voice.get("variety"))}
    rules = Rules(courses.languages[language]["files"]["language"].data)
    report, person = Report(), voice["kind"] == "person"
    if person and engine:
        raise VoiceError("the voice is a person, so no engine can make the clips")
    paths = {i: p for i in needed if (p := folder / f"{i}.wav").is_file()}
    shas = {i: digest(p) for i, p in paths.items()}
    with tempfile.TemporaryDirectory() as work:
        fresh = []
        if engine:
            fresh = [i for i, x in needed.items()
                     if i not in paths or not current(old.get(i), shas[i], x, voice) or failed(old[i])]
        if fresh:
            run(engine, [{"text": needed[i].text, "lang": language, "variety": voice.get("variety"), "voice": name,
                          "readings": needed[i].readings, "out": f"{work}/{i}.wav"} for i in fresh], "engine")
        for i in fresh:
            paths.pop(i, None)
            if (p := pathlib.Path(work, f"{i}.wav")).is_file():
                paths[i], shas[i] = p, digest(p)
        report.made = sum(i in paths for i in fresh)
        heard = {}
        try:
            if recogniser:
                heard = recognise(recogniser, language, [p for i, p in paths.items() if needed[i].clear])
        except VoiceError as e:
            # The engine can need an hour for its clips, so they stay. The check says `not run`.
            report.faults.append(str(e))
        found = {i: r for i, r in old.items() if i not in needed}
        for i, line in needed.items():
            if i not in paths:
                report.faults.append(f"{i}: " + ("the engine wrote no clip" if i in fresh else "there is no clip"))
                continue
            before = old.get(i) if current(old.get(i), shas[i], line, voice) else None
            if before is None and not person and i not in fresh:
                report.faults.append(f"{i}: no record describes this clip: use --engine to make it again")
                continue
            if person and i in old and before is None and old[i]["sha256"] == shas[i]:
                report.faults.append(f"{i}: the person said \"{old[i]['text']}\", and the text is now \"{line.text}\"")
                found[i] = old[i]
                continue
            kept = before or {}
            text, program = heard.get(str(paths[i]), (kept.get("heard"), kept.get("recogniser")))
            results, faults = examine(paths[i], line, rules, text)
            listener = kept.get("listener")
            source = {"release": voice["release"]} if person else {"engine": voice["engine"]}
            day = voice["made"] if person else kept.get("made") or (today or datetime.date.today()).isoformat()
            found[i] = {
                "id": i, "text": line.text, "lang": language, "variety": voice.get("variety"), "voice": name,
                "kind": voice["kind"], **source, "licence": voice["licence"], "made": day, "sha256": shas[i],
                "checks": results, "heard": text, "recogniser": program, "listener": listener}
            report.clips += 1
            report.results.append(results)
            (report.notes if listener else report.faults).extend(f"{i}: {x}" for x in faults)
        folder.mkdir(parents=True, exist_ok=True)
        for i in fresh:
            if i in paths:
                shutil.move(paths[i], folder / f"{i}.wav")
    for i, r in old.items():
        if r["voice"] == name and i not in needed:
            report.faults.append(f"{i}: the unit has no such line now: remove the clip and its record")
    if found:
        write(folder / RECORDS, [found[i] for i in sorted(found)])
    return report
