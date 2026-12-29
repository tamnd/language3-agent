"""Find mistakes in the course files that a program can find."""

import re
import unicodedata
from dataclasses import dataclass

import jsonschema

from . import grammar
from .text import Rules

STATES = ("draft", "checked", "read", "heard", "tried")
OPEN = re.compile(r"^(CC0-1\.0|CC-BY-[234]\.0|KOGL-1|PDDL-1\.0|public-domain)$")
NEW_WORDS = {"a1": 35, "a2": 35, "b1": 50, "b2": 80, "c1": 80, "c2": 80}
SENTENCE = {"a1": 12, "a2": 18}
NEW_PATTERNS, STORY_WORDS = 4, 5
QUOTED = re.compile(r"`[^`]*`|\"[^\"]*\"")


@dataclass(frozen=True)
class Problem:
    where: str
    line: int
    record: str
    text: str
    level: str = "error"        # "error" stops a merge, "note" does not

    def __str__(self):
        record = f" {self.record}:" if self.record else ""
        return f"{self.where}:{self.line}:{' note:' if self.level == 'note' else ''}{record} {self.text}"


class Check:
    def __init__(self, courses):
        self.c = courses
        self.problems = []
        self.words, self.sentences, self.records = {}, {}, {}      # by language
        self.broken = set()                                        # files that do not pass the schema

    def add(self, file, record, text, level="error"):
        self.problems.append(Problem(file.where, file.line(record), record, text, level))

    def run(self, only=()):
        """Check all files. With `only`, return the problems of these languages and pairs."""
        for file in self.c.all_files():
            self.form(file)
        for code, part in self.c.languages.items():
            self.language(code, part)
        for code, part in self.c.pairs.items():
            self.pair(code, part)
        if only:
            folders = tuple(f"{group}/{name}/" for name in only for group in ("languages", "pairs"))
            return [p for p in self.problems if p.where.startswith(folders) or p.where.startswith("shared/")]
        return self.problems

    # Form: one file alone

    def form(self, file):
        if file.error:
            self.broken.add(file.where)
            return self.add(file, "", f"the file is not correct YAML: {file.error}")
        for error in jsonschema.Draft202012Validator(self.c.schemas[file.kind]).iter_errors(file.data):
            place = ".".join(str(p) for p in error.absolute_path)
            self.broken.add(file.where)
            self.add(file, "", f"{place + ': ' if place else ''}{error.message}")
        if file.where in self.broken:
            return
        if not unicodedata.is_normalized("NFC", file.text):
            self.add(file, "", "the text is not in the Unicode form NFC: save it again with an editor that writes NFC")
        self.readers(file)
        if file.kind in ("unit", "pair-unit") and file.data["unit"] != file.path.stem:
            self.add(file, "", f"the unit is {file.data['unit']} and the file is {file.path.name}")

    def readers(self, file):
        state = file.data.get("state")
        if state in STATES[2:] and not file.data.get("readers"):
            self.add(file, "", f"the state is `{state}`, and `readers` has no name")

    def good(self, part, *names):
        """True when these files are there and pass the schema."""
        files = [part["files"].get(n) for n in names]
        return all(f and f.where not in self.broken for f in files)

    # The side of the target language

    def language(self, code, part):
        file = part["files"].get("language")
        if not file:
            where = f"languages/{code}/language.yaml"
            self.problems.append(Problem(where, 1, "", f"the file is missing: run `lhb new language {code}`"))
            return
        if not self.good(part, "language"):
            return
        if file.data["code"] != code:
            self.add(file, "", f"the code is {file.data['code']} and the folder is {code}")
        rules = part["rules"] = Rules(file.data)
        self.words[code], self.sentences[code] = {}, {}
        ids = self.records[code] = {}
        units = {u: f for u, f in part["units"].items() if f.where not in self.broken}
        plan = part["files"]["plan"] if self.good(part, "plan") else None
        sounds = part["files"]["sounds"] if self.good(part, "sounds") else None
        if sounds:
            for contrast in sounds.data["contrasts"]:
                self.identity(ids, code, sounds, contrast["id"])
                for group in contrast["examples"]:
                    self.letters(sounds, contrast["id"], rules, group)
        planned = {u["id"] for u in plan.data["units"]} if plan else set()
        people = plan.data.get("people", {}) if plan else {}
        for unit, f in units.items():
            if plan and unit not in planned:
                self.add(f, "", f"the unit {unit} is not in plan.yaml")
            for word in f.data["words"]:
                self.identity(ids, code, f, word["id"])
                self.source(f, word)
                taught = word.get("unit", unit)
                if taught > unit:
                    self.add(f, word["id"], f"the word belongs to the later unit {taught}")
                if taught != unit and taught in units:
                    self.add(f, word["id"], f"the unit {taught} exists now: move the word to that file")
                self.words[code][word["id"]] = (taught, word)
                self.letters(f, word["id"], rules, [word["text"], *word.get("forms", ())])
                self.word_readings(f, file.data, word)
                if file.data.get("evidence_needed") and not word.get("evidence"):
                    self.add(f, word["id"], "the word has no `evidence`: name a dictionary or a text that has it")
            for sentence in f.data["sentences"]:
                self.identity(ids, code, f, sentence["id"])
                self.source(f, sentence)
                if not sentence["id"].startswith(f"{code}-{unit}-"):
                    self.add(f, sentence["id"], f"the id of a sentence in this file starts with {code}-{unit}-")
                self.sentences[code][sentence["id"]] = (unit, sentence)
            for pattern in f.data["patterns"]:
                self.identity(ids, code, f, pattern["id"])
        index = self.index(code, rules)
        for unit, f in units.items():
            self.unit(code, rules, file.data, unit, f, index, people, sounds)

    def identity(self, ids, code, file, record):
        if record in ids:
            self.add(file, record, f"the id is also in {ids[record]}")
        if record in self.c.retired:
            self.add(file, record, "the id is in retired.csv: use a new one")
        if not record.startswith((f"{code}.", f"{code}-")):
            self.add(file, record, f"an id of this language starts with `{code}`")
        ids[record] = file.where

    def source(self, file, record):
        if record.get("source", "own") == "own":
            return
        if not record.get("credit"):
            self.add(file, record["id"], "a text from another source needs the field `credit`")
        if not OPEN.match(record.get("licence", "")):
            self.add(file, record["id"], f"the licence `{record.get('licence', '')}` cannot go into this repository. "
                                         "Text under a share-alike licence belongs to language3-data")

    def letters(self, file, record, rules, texts):
        strange = sorted({c for text in texts for c in rules.strange(text)})
        if strange:
            names = ", ".join(f"`{c}` U+{ord(c):04X}" for c in strange)
            self.add(file, record, f"these letters are not in `letters` of language.yaml: {names}")

    def word_readings(self, file, language, word):
        names = language.get("readings", {})
        have = word.get("readings", {})
        for name in have:
            if name not in names:
                self.add(file, word["id"], f"language.yaml has no reading `{name}`")
        first = next(iter(names), None)
        if first and first not in have:
            self.add(file, word["id"], f"the reading `{first}` is missing")

    def index(self, code, rules):
        """The words of a language by their text, their forms and their varieties."""
        found = {}
        for record, (_, word) in self.words[code].items():
            for text in {word["text"], *word.get("forms", ()), *word.get("varieties", {}).values()}:
                found.setdefault(rules.bare(text), set()).add(record)
        return found

    def unit(self, code, rules, language, unit, f, index, people, sounds):
        d, level = f.data, unit[:2]
        new = [w["id"] for w in d["words"] if w.get("unit", unit) == unit]
        if len(new) > NEW_WORDS[level]:
            self.add(f, "", f"the unit has {len(new)} new words, and the limit is {NEW_WORDS[level]}")
        if len(d["patterns"]) > NEW_PATTERNS:
            self.add(f, "", f"the unit has {len(d['patterns'])} new patterns, and the limit is {NEW_PATTERNS}")
        used = {}
        for s in d["sentences"]:
            used[s["id"]] = self.sentence(code, rules, language, unit, f, s, index, people)
        lists = {"scene": d["scene"]["lines"], "story": d.get("story", {}).get("lines", [])}
        lists |= {f"pattern {p['id']}": p["examples"] for p in d["patterns"]}
        lists |= {f"task {i}": lines for i, lines in enumerate(d.get("task", {}).get("model", []), 1)}
        for name, lines in lists.items():
            for s in lines:
                if s not in self.sentences[code]:
                    self.add(f, s, f"the {name} points to a sentence that does not exist")
                elif self.sentences[code][s][0] > unit:
                    self.add(f, s, f"the {name} points to a sentence of a later unit")
        story = set(lists["story"])
        for s in used:
            extra = s.rsplit("-", 1)[1].startswith("x")
            if not any(s in lines for lines in lists.values()):
                self.add(f, s, "no pattern, scene, story or task uses this sentence", "note")
            if extra and any(s in lines for name, lines in lists.items() if name != "story"):
                self.add(f, s, "the letter `x` in the id says that only the story uses this sentence")
        taught = {w for s, words in used.items() if "-x" not in s for w in words}
        only_story = {w for s in story & set(used) for w in used[s]} - taught
        if len(only_story & set(new)) > STORY_WORDS:
            self.add(f, "", f"the story has {len(only_story & set(new))} words that only the story uses, "
                            f"and the limit is {STORY_WORDS}")
        for w in new:
            if not any(w in words for words in used.values()):
                self.add(f, w, "no sentence of the unit uses this word", "note")
        sound = d.get("sound")
        if sound and sounds and sound not in {x["id"] for x in sounds.data["contrasts"]}:
            self.add(f, sound, "the sound is not in sounds.yaml")
        if d["state"] != "draft":
            for name, there in (("words", d["words"]), ("patterns", d["patterns"]), ("scene", lists["scene"]),
                                ("story", lists["story"]), ("task", d.get("task"))):
                if not there:
                    self.add(f, "", f"the state is `{d['state']}`, and the unit has no {name}")

    def sentence(self, code, rules, language, unit, f, s, index, people):
        """Check one sentence and return the ids of its words."""
        level, words, found = unit[:2], s["words"], set()
        self.letters(f, s["id"], rules, [s["text"]])
        if rules.bare("".join(words)) != rules.bare(s["text"]):
            self.add(f, s["id"], f"the list `words` does not give the text: `{' '.join(words)}` and `{s['text']}`")
        if len(words) > SENTENCE.get(level, 99):
            self.add(f, s["id"], f"the sentence has {len(words)} words, and the limit is {SENTENCE[level]}")
        for text in s.get("uses", {}):
            if text not in words:
                self.add(f, s["id"], f"`uses` has `{text}`, and the sentence does not have this word")
        for text in words:
            if s.get("uses", {}).get(text):
                ids = {s["uses"][text]} & set(self.words[code])
            else:
                ids = index.get(rules.bare(text), set())
            if not ids:
                self.add(f, s["id"], f"no unit teaches the word `{text}`: add it to `words`")
            elif len(ids) > 1:
                self.add(f, s["id"], f"`{text}` can be {' or '.join(sorted(ids))}: choose one in `uses`")
            else:
                word = next(iter(ids))
                found.add(word)
                if self.words[code][word][0] > unit:
                    self.add(f, s["id"], f"the word `{text}` comes later, in {self.words[code][word][0]}")
        names, have = language.get("readings", {}), s.get("readings", {})
        first = next(iter(names), None)
        if first and first not in have:
            self.add(f, s["id"], f"the reading `{first}` is missing")
        for name, reading in have.items():
            if name not in names:
                self.add(f, s["id"], f"language.yaml has no reading `{name}`")
            if len(reading) != len(words):
                self.add(f, s["id"], f"the reading `{name}` has {len(reading)} parts for {len(words)} words")
        for name in s.get("varieties", {}):
            if name not in language["varieties"]:
                self.add(f, s["id"], f"language.yaml has no variety `{name}`")
        if s.get("who") and people and s["who"] not in people:
            self.add(f, s["id"], f"`{s['who']}` is not one of the people in plan.yaml")
        return found

    # The side of the learner

    def pair(self, code, part):
        target, _, source = code.partition("-from-")
        file = part["files"].get("course")
        if not file:
            where = f"pairs/{code}/course.yaml"
            self.problems.append(Problem(where, 1, "", f"the file is missing: run `lhb new pair {code}`"))
            return
        if not self.good(part, "course"):
            return
        if file.data["pair"] != code:
            self.add(file, "", f"the pair is {file.data['pair']} and the folder is {code}")
        for name in (target, source):
            if name not in self.words:
                self.add(file, "", f"languages/{name}/language.yaml is missing or has errors")
        if target not in self.words or source not in self.words:
            return
        self.prose(file, source, "title", file.data["title"])
        self.prose(file, source, "about", file.data["about"])
        for sound, text in file.data.get("sounds", {}).items():
            if sound not in self.records[target]:
                self.add(file, sound, f"the sound is not in languages/{target}/sounds.yaml")
            self.prose(file, source, sound, text)
        units = self.c.languages[target]["units"]
        for unit, f in part["units"].items():
            if f.where in self.broken:
                continue
            if unit not in units:
                self.add(f, "", f"languages/{target}/units/{unit}.yaml does not exist")
            elif units[unit].where not in self.broken:
                self.pair_unit(code, target, source, f, units[unit])
        for unit in units:
            if unit not in part["units"] and unit not in file.data.get("skip", ()):
                self.add(file, "", f"the unit {unit} is missing: run `lhb new unit {target} {unit}`", "note")

    def pair_unit(self, code, target, source, f, base):
        d, rules = f.data, self.c.languages[target]["rules"]
        level = "note" if d["state"] == "draft" else "error"
        if STATES.index(d["state"]) > STATES.index(base.data["state"]):
            self.add(f, "", f"the state is `{d['state']}`, and {base.where} is only `{base.data['state']}`")
        if not d["can_do"]:
            self.add(f, "", "`can_do` is empty", level)
        self.prose(f, source, "can_do", d["can_do"])
        for group in ("words", "patterns", "sentences"):
            ids = {r["id"] for r in base.data[group]}
            for record in ids - set(d[group]):
                self.add(f, record, f"{group}: `{record}` has no meaning here", level)
            for record, value in d[group].items():
                if record not in ids:
                    self.add(f, record, f"the record is not in {base.where}")
                texts = [value] if isinstance(value, str) else [value.get(k, "x") for k in ("meaning", "title", "text")]
                if not all(texts):
                    self.add(f, record, "the text is empty", level)
                for text in texts:
                    self.prose(f, source, record, text)
        for sentence in base.data["sentences"]:
            mine = d["sentences"].get(sentence["id"], {})
            if "gloss" in mine and len(mine["gloss"]) != len(sentence["words"]):
                self.add(f, sentence["id"], f"the gloss has {len(mine['gloss'])} parts for "
                                            f"{len(sentence['words'])} words")
            if mine.get("meaning") and rules.bare(mine["meaning"]) == rules.bare(sentence["text"]):
                self.add(f, sentence["id"], "the meaning is the text of the target language")
        seen = set()
        for q in d.get("say_in", ()):
            if not q["id"].startswith(f"{code}-{d['unit']}-") or q["id"] in seen:
                self.add(f, q["id"], f"the id is used one time and starts with {code}-{d['unit']}-")
            seen.add(q["id"])
            self.prose(f, source, q["id"], q["situation"])
            for text in q.get("notes", {}).values():
                self.prose(f, source, q["id"], text)
            self.question(f, target, rules, q)
        for text in (d.get("culture"), d.get("task", {}).get("card"), *d.get("task", {}).get("goals", ())):
            if text:
                self.prose(f, source, "", text)
        if d["state"] != "draft" and not d.get("say_in"):
            self.add(f, "", f"the state is `{d['state']}`, and the unit has no `say_in`")

    def question(self, f, target, rules, q):
        try:
            lines = grammar.read(q["answers"], self.c.sets)
        except grammar.GrammarError as e:
            return self.add(f, q["id"], str(e))
        notes, used = q.get("notes", {}), {x.note for x in lines if x.note}
        for note in used - set(notes):
            self.add(f, q["id"], f"the note `{note}` does not exist")
        for note in set(notes) - used:
            self.add(f, q["id"], f"no answer uses the note `{note}`")
        for line in lines:
            if line.kind != "right" and not line.note:
                self.add(f, q["id"], "a line with `~` or `!` needs a note after `::`")
            self.letters(f, q["id"], rules, line.answers)
        accepted = {rules.normal(a) for x in lines if x.kind != "mistake" for a in x.answers}
        for answer in {rules.normal(a) for x in lines if x.kind == "mistake" for a in x.answers} & accepted:
            self.add(f, q["id"], f"`{answer}` is accepted, and it is also a known mistake")
        for answer in q["right"]:
            if rules.normal(answer) not in accepted:
                self.add(f, q["id"], f"`{answer}` is in `right`, and the answers do not accept it")
        for answer in q["wrong"]:
            if rules.normal(answer) in accepted:
                self.add(f, q["id"], f"`{answer}` is in `wrong`, and the answers accept it")
        model = q.get("of")
        if model:
            if model not in self.sentences[target]:
                self.add(f, q["id"], f"the sentence `{model}` does not exist")
            elif rules.normal(self.sentences[target][model][1]["text"]) not in accepted:
                self.add(f, q["id"], f"the answers do not accept the model sentence `{model}`")

    def prose(self, file, source, record, text):
        """Find a text that is in the wrong language, by its letters and by the frequent words of each language."""
        text = QUOTED.sub(" ", text)
        letters = sum(c.isalpha() for c in text)
        strange = self.c.languages[source]["rules"].strange(text)
        if letters >= 5 and len(strange) > letters / 3:
            return self.add(file, record, f"the learner reads `{source}`, and this text has other letters: {text[:60]}")
        words = text.lower().replace(",", " ").replace(".", " ").split()
        if len(words) < 5:
            return
        counts = {code: sum(w in part["files"]["language"].data.get("common", ()) for w in words)
                  for code, part in self.c.languages.items() if code in self.words}
        best = max(counts, key=counts.get)
        if counts[best] > counts[source] + 1:
            self.add(file, record, f"the text looks like `{best}`, and the learner reads `{source}`: {text[:60]}")


def check(courses, only=()):
    return sorted(Check(courses).run(only), key=lambda p: (p.level != "error", p.where, p.line, p.text))
