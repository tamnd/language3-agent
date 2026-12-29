"""Make the course of one pair: join a language with the texts of the learner by their ids.

No file has to exist for the pair. When `pairs/<pair>/` has a text, it stands in the place of the shared text.
"""

import re

from .check import PLACE, POINTS, STATES
from .grammar import read

# The fields of language.yaml that a program needs to compare an answer with the correct ones.
RULES = ("spaces", "fold", "case", "typo_from", "same", "joined_by", "marks", "plain", "marks_missing", "endings",
         "readings")


class JoinError(ValueError):
    pass


def lowest(states):
    return min(states, key=STATES.index, default="draft")


def values(part):
    """The points of grammar of a language that have a value. A new file has `?` for the others."""
    return {p: v for p, v in part["files"]["language"].data.get("grammar", {}).items() if v != "?"}


class Join:
    def __init__(self, courses, code):
        target, _, source = code.partition("-from-")
        for name in (target, source):
            if name not in courses.languages:
                raise JoinError(f"languages/{name} does not exist")
        if target == source:
            raise JoinError(f"`{target}` is the language that the learner speaks")
        if source not in courses.sources():
            raise JoinError(f"languages/{source}/texts does not exist: run `lhb new texts {source}`")
        self.c, self.code, self.target, self.source = courses, code, target, source
        self.goal, self.learner = courses.languages[target], courses.languages[source]
        self.extra = courses.pairs.get(code, {"files": {}, "units": {}})
        self.missing = []
        points = self.learner["texts"].get("points")
        self.points = points.data if points else {}
        self.texts = {}
        for topic in self.learner["topics"].values():
            for group in ("ideas", "messages", "situations"):
                self.texts.setdefault(group, {}).update(topic.data.get(group, {}))

    def text(self, group, name):
        """The text of the learner for an id, or None. A missing text goes into the list."""
        texts = self.points if group in POINTS else self.texts
        found = texts.get(group, {}).get(name)
        if not found and f"{group}: {name}" not in self.missing:
            self.missing.append(f"{group}: {name}")
        return found or None

    def term(self, name):
        """The learner's word for a name in brackets. A name with no text stays as it is."""
        return self.text("terms", name) or name

    def course(self):
        language, course = self.goal["files"]["language"].data, self.learner["texts"].get("course")
        d = course.data if course else {}
        own = language["name"]["own"]
        name = d.get("names", {}).get(self.target) or own
        extra = self.extra["files"].get("course")
        extra = extra.data if extra else {}
        states = [f.data["state"] for f in self.learner["texts"].values()]
        return {
            "pair": self.code, "target": self.target, "source": self.source, "name": name, "own_name": own,
            "title": extra.get("title") or d.get("title", "{language}").replace("{language}", name),
            "about": extra.get("about") or d.get("about", "").replace("{language}", name),
            "readings": {r: d.get("readings", {}).get(r) or r for r in language.get("readings", {})},
            "rules": {k: language[k] for k in RULES if k in language},
            "state": lowest([language["state"], *states]),
            **({"licence": language["licence"]} if "licence" in language else {}),
            "sounds": self.sounds(extra.get("sounds", {})),
            "grammar": self.differences(),
        }

    def sounds(self, extra):
        """The sounds of the target language. A sound is hard when the learner's language does not have its kind."""
        known = self.learner["files"]["language"].data.get("has_sounds", ())
        out = []
        for x in self.goal["files"]["sounds"].data["contrasts"]:
            point = x.get("point")
            text = extra.get(x["id"]) or (self.text("sounds", point) if point else None)
            names = [PLACE.fullmatch(i) for i in x["items"]]
            out.append({"id": x["id"], "kind": x["kind"], "examples": x["examples"],
                        "items": [self.term(m[1]) if m else i for i, m in zip(x["items"], names, strict=True)],
                        "named": [bool(m) for m in names],      # True: the item is in the language of the learner
                        "hard": x["id"] in extra or bool(point and point not in known), "text": text})
        return out

    def differences(self):
        """Each point of grammar in which the two languages differ."""
        goal, mine = values(self.goal), values(self.learner)
        return [self.point(p) for p in goal if p in mine and goal[p] != mine[p]]

    def point(self, point):
        goal, mine = values(self.goal).get(point), values(self.learner).get(point)
        out = {"point": point, "title": self.text("titles", point), "text": self.text("grammar", f"{point}.{goal}")}
        if mine and mine != goal:
            out["yours"] = self.text("grammar", f"{point}.{mine}")
        return out

    def unit(self, name):
        if name not in self.goal["units"]:
            raise JoinError(f"languages/{self.target}/units/{name}.yaml does not exist")
        d = self.goal["units"][name].data
        file = self.extra["units"].get(name)
        extra = file.data if file else {}
        topic = self.learner["topics"].get(d.get("topic"))
        if not topic:
            self.missing.append(f"topic: {d.get('topic')}")
        t = topic.data if topic else {}
        words = {w["id"]: w for u, f in self.goal["units"].items() if u <= name for w in f.data["words"]}
        find = {}
        for w in words.values():
            for text in (w["text"], *w.get("forms", ())):
                find.setdefault(text.lower(), w["id"])

        def meanings(word):
            better = extra.get("words", {}).get(word["id"])
            return [better] if better else [x for x in (self.text("ideas", i) for i in word.get("means", ())) if x]

        def short(word):
            """The first meaning with no remark: `or (in a question)` becomes `or`."""
            return next((re.sub(r"\s*[(（].*?[)）]", "", x) for x in meanings(word)), None)

        def sentence(s):
            better = extra.get("sentences", {}).get(s["id"], {})
            ids = [s.get("uses", {}).get(w) or find.get(w.lower()) for w in s["words"]]
            gloss = better.get("gloss") or [short(words[i]) if i in words else None for i in ids]
            told = better.get("meaning") or (self.text("messages", s["says"]) if s.get("says") else None)
            return {**{k: v for k, v in s.items() if k not in ("says", "state")}, "meaning": told, "gloss": gloss}

        def pattern(p):
            better = extra.get("patterns", {}).get(p["id"], {})
            shared = self.point(p["point"]) if p.get("point") and not better else {}
            form = PLACE.sub(lambda m: f"[{self.term(m[1])}]", p["form"])
            return {"id": p["id"], "form": form, "examples": p["examples"], **shared, **better}

        def question(q):
            lines = [{"kind": x.kind, "note": x.note, "answers": x.answers} for x in read(q["answers"], self.c.sets)]
            for x in extra.get("mistakes", {}).get(q["id"], ()):
                for line in read([x["answer"]], self.c.sets):
                    lines.append({"kind": "mistake", "note": None, "text": x["text"], "answers": line.answers})
            for x in lines:
                if x["note"]:
                    x["text"] = self.text("notes", x["note"])
            return {"id": q["id"], "of": q.get("of"), "situation": self.text("situations", q["asks"]), "lines": lines}

        out = {
            "unit": name, "topic": d.get("topic"), "can_do": t.get("can_do") or None,
            "state": lowest([d["state"], t.get("state", "draft"), self.points.get("state", "draft"),
                             *([extra["state"]] if extra else [])]),
            "words": [{**{k: v for k, v in w.items() if k not in ("means", "state")}, "meanings": meanings(w)}
                      for w in d["words"]],
            "patterns": [pattern(p) for p in d["patterns"]],
            "sentences": [sentence(s) for s in d["sentences"]],
            "questions": [question(q) for q in d.get("questions", ())],
            "scene": d["scene"], "story": d.get("story"), "sound": d.get("sound"),
            "task": {**t.get("task", {}), **d.get("task", {})},
        }
        return out | {k: extra[k] for k in ("contrast", "culture") if k in extra}


def join(courses, code, units=None):
    """The whole course of a pair as one value, with the list of the texts that are missing."""
    j = Join(courses, code)
    course = j.course()
    course["units"] = [j.unit(u) for u in units or j.goal["units"]]
    course["missing"] = j.missing
    return course


def pairs(courses):
    """All pairs that the data makes: each language with units, for each language that has texts."""
    targets = [code for code, part in courses.languages.items() if part["units"]]
    return [f"{t}-from-{s}" for t in targets for s in courses.sources() if s != t]
