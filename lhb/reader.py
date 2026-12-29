"""The page for a reader: one HTML file with all lines of a unit, and the answers that come back from it.

Without a source language, the reader judges the sentences, the words and the answers of the unit.
With `--from`, the reader judges the texts for learners who speak that language.
"""

import base64
import datetime
import hashlib
import json
import pathlib
import re
import unicodedata

import jsonschema
import yaml

from .data import _Unique
from .grammar import read

PAGE = pathlib.Path(__file__).parent / "page"
DEFAULT_TEXTS = "en"
SAMPLE = 8              # the number of answers that the page shows for one line of a question
LIMIT = 2_000_000       # bytes of a file with answers


class ReaderError(ValueError):
    pass


def interface(code):
    """The words of the page itself. A new language of the page is one new file in page/ui/."""
    file = PAGE / f"ui/{code}.json"
    if not file.exists():
        file = PAGE / f"ui/{DEFAULT_TEXTS}.json"
    return file.stem, json.loads(file.read_text(encoding="utf-8"))


class Sheet:
    """The lines of one page. Each line knows the place in the file that it comes from."""

    def __init__(self, courses, code, unit, source=None):
        if code not in courses.languages:
            raise ReaderError(f"languages/{code} does not exist")
        self.c, self.code, self.unit, self.source = courses, code, unit, source
        self.part = courses.languages[code]
        self.file = self.part["units"].get(unit)
        if not self.file or not self.file.data:
            raise ReaderError(f"languages/{code}/units/{unit}.yaml does not exist or has an error")
        self.d, self.items, self.keys, self.missing = self.file.data, [], set(), 0
        plan = self.part["files"].get("plan")
        self.people = plan.data.get("people", {}) if plan and plan.data else {}
        self.sentences = {s["id"]: s for s in self.d["sentences"]}
        if source:
            if source not in courses.sources() or source == code:
                raise ReaderError(f"there are no texts for learners of `{code}` who speak `{source}`")
            self.learner_lines()
        else:
            self.language_lines()
        if not self.items:
            raise ReaderError(f"languages/{code}/units/{unit}.yaml has no line to read yet")

    def add(self, key, kind, texts, file, path, **more):
        """One line for the reader. An empty text cannot be read, and the same key comes only once."""
        texts = [texts] if isinstance(texts, str) else texts
        if not texts or not all(texts):
            self.missing += 1
        elif key not in self.keys:
            self.keys.add(key)
            more = {k: v for k, v in more.items() if v}
            self.items.append({"key": key, "kind": kind, "texts": texts, "file": file, "path": path, **more})

    def order(self):
        """The sentences: the scene, then the others, then the story. Each has the line before it."""
        scene, story = self.d["scene"]["lines"], (self.d.get("story") or {}).get("lines", [])
        rest = [s for s in self.sentences if s not in scene and s not in story]
        for kind, lines in (("scene", scene), ("sentence", rest), ("story", story)):
            before = None
            for name in lines:
                if name in self.sentences:
                    yield kind, self.sentences[name], before
                    before = self.sentences[name] if kind != "sentence" else None

    def speaker(self, sentence):
        person = self.people.get(sentence.get("who"), {})
        return ", ".join(str(person[k]) for k in ("name", "age") if person.get(k))

    def said(self, sentence):
        return sentence and {"who": self.speaker(sentence), "text": sentence["text"]}

    @staticmethod
    def reading(record):
        """The first reading of a word or a sentence, as pinyin."""
        value = next(iter(record.get("readings", {}).values()), None)
        return " ".join(value) if isinstance(value, list) else value

    # For a reader of the language

    def language_lines(self):
        d, varieties = self.d, self.part["files"]["language"].data["varieties"]
        at = {s["id"]: i for i, s in enumerate(d["sentences"])}
        place, story = d["scene"].get("place"), d.get("story") or {}
        place = {"lang": DEFAULT_TEXTS, "text": place} if place else None
        lines = list(self.order())

        def sentence(kind, s, before):
            path = ("sentences", at[s["id"]])
            self.add(s["id"], kind, s["text"], self.file, path, who=self.speaker(s), reading=self.reading(s),
                     place=place if kind == "scene" else None, before=self.said(before))
            for v, text in s.get("varieties", {}).items():
                self.add(f"{s['id']}/{v}", "variety", text, self.file, (*path, "varieties", v),
                         note=varieties.get(v, v))

        for kind, s, before in lines:
            if kind != "story":
                sentence(kind, s, before)
        for i, q in enumerate(d.get("questions", ())):
            for j, line in enumerate(read(q["answers"], self.c.sets)):
                n, texts = len(line.answers), line.answers
                if n > SAMPLE:
                    texts = [texts[k * (n - 1) // (SAMPLE - 1)] for k in range(SAMPLE)]
                self.add(f"{q['id']}/{j + 1}", f"answers-{line.kind}", texts, self.file, ("questions", i, "answers", j),
                         task=self.situation(q["asks"]), total=n if n > SAMPLE else None)
        if story.get("title"):
            self.add("story.title", "title", story["title"], self.file, ("story", "title"))
        for kind, s, before in lines:
            if kind == "story":
                sentence(kind, s, before)
        for i, w in enumerate(d["words"]):
            used = next((s["text"] for s in self.sentences.values() if w["text"] in s["words"]), None)
            facts = [{"name": k, "text": v if isinstance(v, str) else ", ".join(v)} for k in ("forms", "classifier")
                     if (v := w.get(k))]
            facts += [{"place": varieties.get(v, v), "text": text} for v, text in w.get("varieties", {}).items()]
            self.add(w["id"], "word", w["text"], self.file, ("words", i), reading=self.reading(w), facts=facts,
                     example=used)

    def situation(self, name):
        """The situation in the language of the reader, or the short English text for writers."""
        for file in self.c.languages[self.code]["topics"].values():
            if file.data and file.data.get("situations", {}).get(name):
                return {"lang": self.code, "text": file.data["situations"][name]}
        text = next((t.data["situations"][name] for t in self.c.topics.values()
                     if t.data and name in t.data.get("situations", {})), None)
        return {"lang": DEFAULT_TEXTS, "text": text} if text else None

    # For a reader of the texts for learners

    def shared(self, kind, group, name, **more):
        """A text of the learner's language that all pairs use."""
        part = self.c.languages[self.source]
        for file in (*part["texts"].values(), *part["topics"].values()):
            found = (file.data or {}).get(group)
            if isinstance(found, dict) and name in found:
                return self.add(f"{group}: {name}", kind, found[name], file, (group, name), **more)
        self.missing += 1

    def learner_lines(self):
        d = self.d
        topic = self.c.languages[self.source]["topics"].get(d.get("topic"))
        texts = topic.data if topic and topic.data else {}
        extra = self.c.pairs.get(f"{self.code}-from-{self.source}", {}).get("units", {}).get(self.unit)
        own = extra.data if extra and extra.data else {}
        values = self.part["files"]["language"].data.get("grammar", {})

        if topic:
            self.add("can_do", "can-do", texts.get("can_do"), topic, ("can_do",))
        for _, s, before in self.order():
            more = {"target": s["text"], "who": self.speaker(s), "before": self.said(before)}
            better = own.get("sentences", {}).get(s["id"], {})
            if better.get("meaning"):
                self.add(f"pair {s['id']}", "meaning", better["meaning"], extra, ("sentences", s["id"], "meaning"),
                         **more)
            elif s.get("says"):
                self.shared("meaning", "messages", s["says"], **more)
        for w in d["words"]:
            if w["id"] in own.get("words", {}):
                self.add(f"pair {w['id']}", "word-meaning", own["words"][w["id"]], extra, ("words", w["id"]),
                         target=w["text"])
                continue
            for idea in w.get("means", ()):
                self.shared("word-meaning", "ideas", idea, target=w["text"])
        for p in d["patterns"]:
            better, point = own.get("patterns", {}).get(p["id"], {}), p.get("point")
            for field, text in better.items():
                self.add(f"pair {p['id']}.{field}", "rule", text, extra, ("patterns", p["id"], field), target=p["form"])
            if point and not better:
                self.shared("rule", "titles", point, target=p["form"])
                self.shared("rule", "grammar", f"{point}.{values.get(point)}", target=p["form"])
        for q in d.get("questions", ()):
            self.shared("situation", "situations", q["asks"])
            for line in read(q["answers"], self.c.sets):
                if line.note:
                    self.shared("note", "notes", line.note, target=line.answers[0])
            for i, x in enumerate(own.get("mistakes", {}).get(q["id"], ())):
                self.add(f"pair {q['id']}/{i + 1}", "note", x["text"], extra, ("mistakes", q["id"], i, "text"),
                         target=x["answer"])
        task = texts.get("task", {})
        for field in ("card", "partner"):
            if task.get(field):
                self.add(f"task.{field}", "task", task[field], topic, ("task", field))
        for i, goal in enumerate(task.get("goals", ())):
            self.add(f"task.goals.{i + 1}", "goal", goal, topic, ("task", "goals", i))
        for i, x in enumerate(own.get("contrast", ())):
            self.add(f"contrast.{x['id']}", "note", x["because"], extra, ("contrast", i, "because"),
                     target=f"{x['learner_says']} → {x['say']}")
        if own.get("culture"):
            self.add("culture", "culture", own["culture"], extra, ("culture",))

    # The page

    def data(self):
        """What the page needs. It has no paths of files."""
        reads = self.source or self.code
        rules = {c: self.c.languages[c]["files"]["language"].data for c in (self.code, reads)}
        shown = [{k: v for k, v in x.items() if k not in ("file", "path")} for x in self.items]
        name, words = interface(reads)
        return {"language": self.code, "unit": self.unit, "from": self.source, "name": rules[self.code]["name"]["own"],
                "dir": {c: r["direction"] for c, r in rules.items()}, "reads": reads, "ui": words, "ui_lang": name,
                "ui_dir": words["dir"], "items": shown}


def in_script(value):
    """JSON that cannot end the script element, whatever a text of the course says."""
    text = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    for sign in "<>&\u2028\u2029":
        text = text.replace(sign, f"\\u{ord(sign):04x}")
    return text


def html(sheet):
    """The page as one file. The browser runs only our script, and the page can load nothing."""
    data = sheet.data()
    css, js = ((PAGE / f"reader.{x}").read_text(encoding="utf-8") for x in ("css", "js"))
    hashes = [base64.b64encode(hashlib.sha256(x.encode()).digest()).decode() for x in (css, js)]
    parts = {"LANG": data["ui_lang"], "DIR": data["ui_dir"], "CSS": css, "JS": js, "DATA": in_script(data),
             "CSS_HASH": hashes[0], "JS_HASH": hashes[1]}
    template = (PAGE / "reader.html").read_text(encoding="utf-8")
    return re.sub(r"@([A-Z_]+)@", lambda m: parts[m[1]], template)


# The answers that come back

def plain(text):
    """A text from outside for the terminal: one line with no control characters.

    The two joiners stay, because some scripts need them inside a word.
    """
    bad = ("Cc", "Cf", "Cs", "Zl", "Zp")
    return " ".join("".join(
        " " if unicodedata.category(c) in bad and c not in "\u200c\u200d" else c for c in text).split())


def take(path):
    """The answers of a reader. The file comes from outside, so nothing in it is trusted."""
    if path.stat().st_size > LIMIT:
        raise ReaderError(f"{path.name} has more than {LIMIT // 1_000_000} MB, so it is not a file from the page")
    try:
        found = json.loads(path.read_text(encoding="utf-8-sig"))
        jsonschema.validate(found, json.loads((PAGE / "answers.json").read_text(encoding="utf-8")))
        datetime.date.fromisoformat(found["date"])
    except (ValueError, RecursionError):
        raise ReaderError(f"{path.name} is not a file with the answers of a reader") from None
    except jsonschema.ValidationError as e:
        where = "/".join(map(str, e.absolute_path)) or "the file"
        raise ReaderError(f"{path.name} is not a file with the answers of a reader: look at `{where[:80]}`") from None
    return found


def line_of(text, path):
    """The line of a value in a YAML file, by its keys and numbers."""
    node = yaml.compose(text, yaml.SafeLoader)
    line = node.start_mark.line
    for step in path:
        if isinstance(node, yaml.MappingNode):
            key, node = next((k, v) for k, v in node.value if k.value == str(step))
            line = key.start_mark.line
        else:
            node = node.value[step]
            line = node.start_mark.line
    return line + 1


def finding(item, answer):
    """True when the reader does not agree with the course."""
    if answer.get("correction") or answer.get("remark"):
        return True
    if item["kind"] == "answers-mistake":
        return answer["verdict"] == "natural"
    return answer["verdict"] == "wrong" or (answer["verdict"] == "understandable" and item["kind"] != "answers-noted")


def report(sheet, found):
    """What the reader says, as lines for the writer, and a list of reasons why nobody can sign the unit yet."""
    items, out, open_points = {x["key"]: x for x in sheet.items}, [], 0
    changed, answered = [], set()
    for a in found["answers"]:
        item = items.get(a["key"])
        if not item or item["texts"] != a["texts"]:
            changed.append(plain(a["key"]))
            if not item:
                continue
        elif a["key"] not in answered:
            answered.add(a["key"])
        if finding(item, a):
            open_points += 1
            place = f"{item['file'].where}:{line_of(item['file'].text, item['path'])}"
            out.append(f"{place}: {item['key']}: {a['verdict']}: {plain(' | '.join(a['texts']))}")
            out += [f"  {k}: {plain(a[k])}" for k in ("correction", "remark") if a.get(k)]
            if item["texts"] != a["texts"]:
                out.append(f"  now: {' | '.join(item['texts'])}")
    if found.get("remark"):
        open_points += 1
        out.append(f"general remark: {plain(found['remark'])}")
    name = plain(found["reader"])
    course = f"{sheet.code} {sheet.unit}" + (f" from {sheet.source}" if sheet.source else "")
    head = f"{course}, read by {name or 'a person with no name'} on {found['date']}"
    out.append(f"{len(answered)} of {len(items)} lines read, open points: {open_points}")
    reasons = []
    if not name:
        reasons.append("the file has no name")
    if open_points:
        reasons.append(f"the reader does not agree with the course yet (open points: {open_points})")
    if changed:
        reasons.append(f"{len(changed)} lines have changed since the reader saw them: {', '.join(changed[:5])}")
    if len(answered) < len(items):
        reasons.append(f"{len(items) - len(answered)} lines have no answer")
    if sheet.missing:
        reasons.append(f"{sheet.missing} texts are empty")
    return [head, *out], reasons


def sign(sheet, found):
    """Write the name of the reader and the state `read` into the file of the unit."""
    if sheet.source:
        raise ReaderError("only a unit can be signed here: the texts for learners are in more than one file")
    if sheet.d["state"] != "checked":
        raise ReaderError(f"the state of the unit is `{sheet.d['state']}`, and a reader can only sign a `checked` unit")
    entry, path = json.dumps(f"{plain(found['reader'])} {found['date']}", ensure_ascii=False), sheet.file.path
    lines = sheet.file.text.splitlines(keepends=True)
    names = [*(json.dumps(r, ensure_ascii=False) for r in sheet.d.get("readers", ())), entry]
    state = next(i for i, x in enumerate(lines) if re.match(r"state:\s*checked\b", x))
    lines[state] = lines[state].replace("checked", "read", 1) + f"readers: [{', '.join(names)}]\n"
    text = "".join(x for i, x in enumerate(lines) if i == state or not x.startswith("readers:"))
    expected = {**sheet.d, "state": "read", "readers": [json.loads(x) for x in names]}
    try:
        same = yaml.load(text, _Unique) == expected
    except yaml.YAMLError:
        same = False
    if not same:
        raise ReaderError(f"{sheet.file.where}: write `state` and `readers` by hand, because the file has another form")
    path.write_text(text, encoding="utf-8")
