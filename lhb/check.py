"""Find mistakes in the course files that a program can find."""

import difflib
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
GROUPS = ("ideas", "messages", "situations")
POINTS = ("titles", "grammar", "sounds", "notes", "terms")
PLACE = re.compile(r"\[([^\[\]]{2,})\]")      # a name in brackets, as `[thing]`. A single letter, as `[A]`, is no name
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
        self.core_ids = {group: {} for group in (*GROUPS, *POINTS)}     # id: topic
        self.needed = {group: {} for group in self.core_ids}            # id: the languages that use it
        self.values, self.accepted, self.topics_used = {}, {}, set()

    def add(self, file, record, text, level="error"):
        self.problems.append(Problem(file.where, file.line(record), record, text, level))

    def run(self, only=()):
        """Check all files. With `only`, return the problems of these languages and pairs."""
        for file in self.c.all_files():
            self.form(file)
        self.core()
        for code, part in self.c.languages.items():
            self.language(code, part)
        for code in self.c.sources():
            self.texts(code, self.c.languages[code])
        for code, part in self.c.pairs.items():
            self.pair(code, part)
        if only:
            folders = tuple(f"{group}/{name}/" for name in only for group in ("languages", "pairs"))
            return [p for p in self.problems if p.where.startswith(folders) or p.where.startswith(("shared/", "core/"))]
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
        if "licence" in file.data and not (self.c.root / "languages" / code / "LICENSE").exists():
            self.add(file, "licence", f"a language with its own licence needs the file languages/{code}/LICENSE")
        rules = part["rules"] = Rules(file.data)
        self.words[code], self.sentences[code] = {}, {}
        ids = self.records[code] = {}
        units = {u: f for u, f in part["units"].items() if f.where not in self.broken}
        plan = part["files"]["plan"] if self.good(part, "plan") else None
        sounds = part["files"]["sounds"] if self.good(part, "sounds") else None
        for point, value in file.data.get("grammar", {}).items():
            if not self.known(file, point, "titles", point) or value == "?":
                continue
            if value not in self.values[point]:
                self.add(file, point, f"core/points.yaml has no value `{value}` for `{point}`")
            else:
                self.need("grammar", f"{point}.{value}", code)
        if "?" in file.data.get("grammar", {}).values():
            self.add(file, "grammar", "some points have `?` and no value",
                     "note" if file.data["state"] == "draft" else "error")
        for sound in file.data.get("has_sounds", ()):
            if sound not in self.core_ids["sounds"] and not self.core_broken:
                self.add(file, sound, f"core/ has no `{sound}` in `sounds`: {self.near('sounds', sound)}")
        if sounds:
            for contrast in sounds.data["contrasts"]:
                if contrast.get("point"):
                    self.known(sounds, contrast["id"], "sounds", contrast["point"])
                for name in (m[1] for item in contrast["items"] if (m := PLACE.fullmatch(item))):
                    self.known(sounds, contrast["id"], "terms", name)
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
            self.meanings(code, unit, f, file.data)
            self.questions(code, rules, unit, f)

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
        language = self.c.languages[file.where.split("/")[1]]["files"]["language"]
        own = language.data.get("licence") if language else None
        if record.get("licence", "") != own and not OPEN.match(record.get("licence", "")):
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

    # The core: ideas, messages, situations and points for all languages

    def core(self):
        """Collect the ids of the core. An id is there one time in all topics."""
        self.core_broken = any(where.startswith("core/") for where in self.broken)
        for topic, file in self.c.topics.items():
            if file.where in self.broken:
                continue
            if file.data["topic"] != topic:
                self.add(file, "", f"the topic is {file.data['topic']} and the file is {file.path.name}")
            for group in GROUPS:
                for record in file.data.get(group, {}):
                    if record in self.core_ids[group]:
                        self.add(file, record, f"{group}: the id is also in the topic {self.core_ids[group][record]}")
                    self.core_ids[group][record] = topic
        file = self.c.points
        if file and file.where not in self.broken:
            for point, d in file.data["grammar"].items():
                self.core_ids["titles"][point] = "points"
                self.values[point] = set(d["values"])
                self.core_ids["grammar"].update({f"{point}.{v}": "points" for v in d["values"]})
            for group in ("sounds", "notes", "terms"):
                self.core_ids[group].update(dict.fromkeys(file.data.get(group, ()), "points"))

    def known(self, file, record, group, name):
        """True when the core has this id. It also remembers that a language needs a text for it."""
        if name not in self.core_ids[group]:
            if self.core_broken:
                return False        # the first error is in the core, and the others follow from it
            self.add(file, record, f"core/ has no `{name}` in `{group}`: {self.near(group, name)}")
            return False
        self.need(group, name, file.where.split("/")[1])
        return True

    def need(self, group, name, code):
        self.needed[group].setdefault(name, set()).add(code)

    def near(self, group, name):
        close = difflib.get_close_matches(name, self.core_ids[group], 1)
        return f"is it `{close[0]}`?" if close else "add it to core/ first"

    def meanings(self, code, unit, f, language):
        """Check that the words, the sentences, the patterns and the questions of a unit point to the core."""
        d, level = f.data, "note" if f.data["state"] == "draft" else "error"
        if d.get("topic"):
            if d["topic"] in self.c.topics:
                self.topics_used.add(d["topic"])
            else:
                self.add(f, "", f"core/topics/{d['topic']}.yaml does not exist: run `lhb new topic {d['topic']}`")
        else:
            self.add(f, "", "the unit has no `topic`", level)
        for w in d["words"]:
            if not w.get("means") and w["kind"] != "name":
                self.add(f, w["id"], "the word has no `means`", level)
            for idea in w.get("means", ()):
                self.known(f, w["id"], "ideas", idea)
        for s in d["sentences"]:
            if s.get("says"):
                self.known(f, s["id"], "messages", s["says"])
            else:
                self.add(f, s["id"], "the sentence has no `says`", level)
        for p in d["patterns"]:
            for name in PLACE.findall(p["form"]):
                self.known(f, p["id"], "terms", name)
            point = p.get("point")
            if not point:
                self.add(f, p["id"], "the pattern has no `point`", level)
            elif point not in self.values:
                if not self.core_broken:
                    self.add(f, p["id"], f"core/points.yaml has no point `{point}`: {self.near('titles', point)}")
            elif language.get("grammar", {}).get(point, "?") == "?":
                self.add(f, p["id"], f"`grammar` in language.yaml has no value for `{point}`")
        if level == "error" and not d.get("questions"):
            self.add(f, "", f"the state is `{d['state']}`, and the unit has no questions")

    # The questions and their answers

    def questions(self, code, rules, unit, f):
        for q in f.data.get("questions", ()):
            self.identity(self.records[code], code, f, q["id"])
            if not q["id"].startswith(f"{code}-{unit}-"):
                self.add(f, q["id"], f"the id of a question in this file starts with {code}-{unit}-")
            self.known(f, q["id"], "situations", q["asks"])
            self.question(f, code, rules, q)

    def answers(self, f, record, rules, lines):
        """Read a grammar. It returns no lines when the grammar has an error."""
        try:
            found = grammar.read(lines, self.c.sets)
        except grammar.GrammarError as e:
            self.add(f, record, str(e))
            return []
        for line in found:
            self.letters(f, record, rules, line.answers)
        return found

    def question(self, f, target, rules, q):
        lines = self.answers(f, q["id"], rules, q["answers"])
        if not lines:
            return
        for note in sorted({x.note for x in lines if x.note}):
            self.known(f, q["id"], "notes", note)
        for line in lines:
            if line.kind != "right" and not line.note:
                self.add(f, q["id"], "a line with `~` or `!` needs a note after `::`")
        accepted = {rules.normal(a) for x in lines if x.kind != "mistake" for a in x.answers}
        self.accepted[q["id"]] = accepted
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

    # The texts that a learner reads: one time for each language of learners

    def texts(self, code, part):
        """Check the texts of one language of learners. They work for all languages that a person can learn."""
        if "language" not in part["files"] or code not in self.words:
            return
        have = {group: set() for group in self.core_ids}
        files = [*part["texts"].values(), *part["topics"].values()]
        for f in files:
            if f.where in self.broken:
                continue
            d = f.data
            groups = GROUPS if f.kind == "texts-topic" else POINTS if f.kind == "texts-points" else ()
            topic = f.path.stem if f.kind == "texts-topic" else "points"
            for group in groups:
                for record, text in d.get(group, {}).items():
                    if self.core_ids[group].get(record) != topic and not self.core_broken:
                        self.add(f, record, f"core/ has no `{record}` in `{group}` of {topic}")
                    if text:
                        have[group].add(record)
                    self.text(f, code, record, text)
            if f.kind == "texts-topic":
                if d["topic"] != topic or topic not in self.c.topics:
                    self.add(f, "", f"the topic is {d['topic']} and the file is {f.path.name}: core/topics/ needs it")
                if d.get("can_do") or "can_do" in self.c.topics.get(topic, f).data:
                    self.text(f, code, "can_do", d.get("can_do", ""))
                task = d.get("task", {})
                for text in (task.get("card"), *task.get("goals", ()), task.get("partner")):
                    if text is not None:
                        self.text(f, code, "task", text)
            if f.kind == "texts-course":
                for name in ("title", "about"):
                    self.text(f, code, name, d[name].replace("{language}", "`name`"))
                for name in d["names"]:
                    if name not in self.c.languages:
                        self.add(f, name, f"languages/{name} does not exist")
        missing = sorted(r for group, ids in self.needed.items() for r in ids
                         if r not in have[group] and ids[r] - {code})
        if missing:
            self.problems.append(Problem(f"languages/{code}/texts/", 1, "", f"{len(missing)} texts are missing: "
                                 f"{', '.join(missing[:5])}{' ...' if len(missing) > 5 else ''}. "
                                 f"Run `lhb new texts {code}`", "note"))

    def text(self, f, source, record, text):
        if not text:
            return self.add(f, record, "the text is empty", "note" if f.data["state"] == "draft" else "error")
        self.prose(f, source, record, text)

    # The extra texts of one pair

    def pair(self, code, part):
        target, _, source = code.partition("-from-")
        for name in (target, source):
            if name not in self.words:
                where = f"pairs/{code}"
                self.problems.append(Problem(where, 1, "", f"languages/{name}/language.yaml is missing or has errors"))
        if target not in self.words or source not in self.words:
            return
        file = part["files"].get("course")
        if file and file.where not in self.broken:
            if file.data["pair"] != code:
                self.add(file, "", f"the pair is {file.data['pair']} and the folder is {code}")
            for name in ("title", "about"):
                if name in file.data:
                    self.prose(file, source, name, file.data[name])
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
                self.pair_unit(target, source, f, units[unit])

    def pair_unit(self, target, source, f, base):
        d, rules = f.data, self.c.languages[target]["rules"]
        for group in ("words", "patterns", "sentences"):
            ids = {r["id"]: r for r in base.data[group]}
            for record, value in d.get(group, {}).items():
                if record not in ids:
                    self.add(f, record, f"the record is not in {base.where}")
                    continue
                texts = [value] if isinstance(value, str) else [v for v in value.values() if isinstance(v, str)]
                for text in texts:
                    self.text(f, source, record, text)
                parts, words = value.get("gloss") if isinstance(value, dict) else None, ids[record].get("words")
                if parts and len(parts) != len(words):
                    self.add(f, record, f"the gloss has {len(parts)} parts for {len(words)} words")
        for question, mistakes in d.get("mistakes", {}).items():
            if question not in self.accepted:
                self.add(f, question, f"the question is not in {base.where}")
                continue
            for mistake in mistakes:
                self.prose(f, source, question, mistake["text"])
                for line in self.answers(f, question, rules, [mistake["answer"]]):
                    for answer in {rules.normal(a) for a in line.answers} & self.accepted[question]:
                        self.add(f, question, f"`{answer}` is accepted, and it is also a known mistake")
        for x in d.get("contrast", ()):
            self.prose(f, source, x["id"], x["because"])
        if d.get("culture"):
            self.prose(f, source, "", d["culture"])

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
