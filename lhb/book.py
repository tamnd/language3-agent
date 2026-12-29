"""Make a book, as EPUB and as PDF, from the course of a pair and from chapters in Markdown.

A book is one tree of nodes. `epub.py` and `pdf.py` write the same tree, so the two files have the same text.
All words of the book itself come from labels, because the reader reads them in the language of the learner.
"""

import json
import pathlib
import re
from dataclasses import dataclass, field

from .check import STATES
from .data import load
from .join import join, lowest

HERE = pathlib.Path(__file__).parent
FONTS = json.loads((HERE / "fonts.json").read_text(encoding="utf-8"))
BLOCKS = {"heading_open": None, "paragraph_open": "p", "bullet_list_open": "ul", "ordered_list_open": "ol",
          "list_item_open": "li", "blockquote_open": "blockquote", "table_open": "table", "thead_open": "thead",
          "tbody_open": "tbody", "tr_open": "tr", "th_open": "th", "td_open": "td", "strong_open": "strong",
          "em_open": "em", "link_open": "a"}


class BookError(ValueError):
    pass


@dataclass
class Node:
    """An element: the names are those of HTML. The name `span` with `lang` marks a text in another language."""
    tag: str
    children: list
    attrs: dict = field(default_factory=dict)


def el(tag, *children, **attrs):
    return Node(tag, [c for c in children if c not in (None, "")], attrs)


@dataclass
class Book:
    name: str           # the name of the files
    title: str
    language: str       # the language of the learner
    scripts: dict       # the script of each language in the book, by code
    labels: dict
    state: str
    own_title: Node | None = None
    about: str = ""
    licence: str = ""
    edition: str = ""
    date: str = ""      # YYYY-MM-DD
    missing: int = 0
    chapters: list = field(default_factory=list)       # nodes with the tag `section`

    def tag(self, code):
        """The language tag of BCP 47. It has the script when the language alone does not tell the form of a letter."""
        script = self.scripts.get(code, "Latn")
        return f"{code}-{script}" if FONTS["scripts"].get(script, {}).get("subtag") and "-" not in code else code


# Chapters in Markdown

def markdown(text, where):
    """Read Markdown into nodes. The only HTML in it is `<span lang="xx">`, and it marks a text in another language."""
    from markdown_it import MarkdownIt
    top = Node("section", [])
    stack = [top]

    def walk(tokens):
        for t in tokens:
            if t.type == "inline":
                walk(t.children)
            elif t.type == "text":
                stack[-1].children.append(t.content)
            elif t.type == "softbreak":
                stack[-1].children.append(" ")
            elif t.type == "hardbreak":
                stack[-1].children.append(el("br"))
            elif t.type == "code_inline":
                stack[-1].children.append(el("code", t.content))
            elif t.type == "html_inline":
                span(t.content)
            elif t.type in BLOCKS:
                node = Node(BLOCKS[t.type] or t.tag, [])
                if t.type == "link_open":
                    node.attrs["href"] = t.attrs["href"]
                    if not node.attrs["href"].startswith(("https://", "http://", "mailto:")):
                        raise BookError(f"{where}: a link in a book needs a full address: {node.attrs['href']}")
                stack[-1].children.append(node)
                stack.append(node)
            elif t.nesting == -1:
                stack.pop()
            elif t.type != "text_special" and t.type != "html_block":
                raise BookError(f"{where}: a book has no `{t.type}` yet")
            elif t.type == "text_special":
                stack[-1].children.append(t.content)
            elif not t.content.startswith("<!--"):
                raise BookError(f"{where}: HTML in a chapter is only `<span lang=\"xx\">`: {t.content.strip()[:40]}")

    def span(text):
        if text == "</span>" and stack[-1].tag == "span":
            stack.pop()
        elif text.startswith('<span lang="') and text.endswith('">'):
            node = Node("span", [], {"lang": text[12:-2]})
            stack[-1].children.append(node)
            stack.append(node)
        else:
            raise BookError(f"{where}: HTML in a chapter is only `<span lang=\"xx\">`: {text}")

    walk(MarkdownIt("commonmark").enable("table").parse(text))
    if stack != [top]:
        raise BookError(f"{where}: a span has no end")
    if not top.children or top.children[0].tag != "h1":
        raise BookError(f"{where}: a chapter starts with a title, as `# Title`")
    return top


def chapters(folder):
    """The settings of a folder and its chapters, in the order of the file names."""
    path = folder / "book.yaml"
    if not path.exists():
        raise BookError(f"{path} does not exist")
    info = load(path)
    for name in ("state", "language"):
        if name not in info:
            raise BookError(f"{path} has no `{name}`")
    if info["state"] not in STATES:
        raise BookError(f"{path}: the state is one of {', '.join(STATES)}")
    if STATES.index(info["state"]) >= 2 and not info.get("readers"):
        raise BookError(f"{path}: the state is `{info['state']}`, and `readers` has no name")
    return info, [markdown(p.read_text(encoding="utf-8"), p.name) for p in sorted(folder.glob("[0-9]*.md"))]


def mark(node, same):
    """Mark each foreign word in a sentence that has the script of the book, so that the book shows it in italics."""
    for x in node.children:
        if isinstance(x, Node) and x.tag == "span" and x.attrs["lang"] in same:
            x.attrs["kind"] = "word"
        elif isinstance(x, Node) and x.tag not in ("h1", "h2", "h3", "table"):
            mark(x, same)


# The course of a pair

def ruby(word, reading):
    """A word with its reading above. The letters that are in both stay without a reading, as in 食べます."""
    a, b = 0, 0
    if not reading or reading == word:
        return [word]
    while a < min(len(word), len(reading)) - 1 and word[a] == reading[a]:
        a += 1
    while b < min(len(word), len(reading)) - a - 1 and word[-1 - b] == reading[-1 - b]:
        b += 1
    end = len(word) - b
    middle = el("ruby", word[a:end], el("rt", reading[a:len(reading) - b].strip()))
    return [x for x in (word[:a], middle, word[end:]) if x]


class CourseBook:
    def __init__(self, courses, code, labels):
        self.join = join(courses, code)
        self.labels, self.target = labels, self.join["target"]
        self.reading = next(iter(self.join["readings"]), None)
        plan = courses.languages[self.target]["files"].get("plan")
        units = self.join["units"]
        self.known_words = {t.lower() for u in units for w in u["words"] for t in (w["text"], *w.get("forms", ()))}
        self.known_sentences = [s["text"].lower() for u in units for s in u["sentences"]]
        self.people = {k: v["name"] for k, v in (plan.data.get("people", {}) if plan else {}).items()}

    def t(self, *children):
        """A text in the language that the learner learns."""
        return Node("span", list(children), {"lang": self.target})

    def word(self, w):
        return self.t(*ruby(w["text"], w.get("readings", {}).get(self.reading)))

    def sentence(self, s):
        """The sentence with a reading above each word. The words have no punctuation, so find each one in the text."""
        readings, text, place, out = s.get("readings", {}).get(self.reading), s["text"], 0, []
        if not readings:
            return self.t(text)
        for word, reading in zip(s["words"], readings, strict=True):
            at = text.lower().find(word.lower(), place)
            if at < 0:
                return self.t(text)
            out += [text[place:at], *ruby(text[at:at + len(word)], reading)]
            place = at + len(word)
        return self.t(*[x for x in (*out, text[place:]) if x])

    def form(self, text):
        """The form of a pattern. A name in brackets, as `[thing]`, is in the language of the reader."""
        return [x if x.startswith("[") else self.t(x) for x in re.split(r"(\[[^\[\]]+\])", text) if x]

    def told(self, text):
        """A text for the learner. A word between `` ` `` is bold, and it has its tag when the course teaches it."""
        parts = re.split(r"`([^`]*)`", text or "…")
        return [p if i % 2 == 0 else el("strong", self.t(p) if self.taught(p) else p) for i, p in enumerate(parts) if p]

    def taught(self, text):
        text = text.lower().strip(" .?!。？！…")
        return text in self.known_words or (" " in text and any(text in s for s in self.known_sentences))

    def lead(self, name, text, tag="p"):
        """A paragraph that starts with a bold label."""
        return el(tag, el("strong", self.labels[name], self.labels["colon"]), *self.told(text)) if text else None

    def line(self, s):
        name = self.people.get(s.get("who"))
        return el("p", *([el("strong", self.t(name), ":"), " "] if name else []), self.sentence(s), kind="line")

    def meaning(self, s):
        gloss = s["gloss"] if all(s.get("gloss") or [None]) and len(s["words"]) > 1 else None
        return el("div", self.line(s), el("p", " · ".join(gloss), kind="gloss") if gloss else None,
                  el("p", *self.told(s["meaning"]), kind="meaning"))

    def sound(self, x):
        pairs = "; ".join(" / ".join(group) for group in x["examples"])
        text = [self.labels["colon"], *self.told(x["text"])] if x["text"] else []
        items = [name if own else self.t(name) for name, own in zip(x["items"], x["named"], strict=True)]
        return el("p", el("strong", *[y for i in items for y in (" / ", i)][1:]), *text, " ", self.t(pairs))

    def front(self):
        """What is different for this learner: the sounds and the grammar."""
        c, out = self.join, []
        hard = [x for x in c["sounds"] if x["hard"]]
        if hard:
            out.append(el("section", el("h1", self.labels["sounds"]), *map(self.sound, hard)))
        points = [p for p in c["grammar"] if p["title"] and p["text"]]
        if points:
            out.append(el("section", el("h1", self.labels["about_language"]), *map(self.point, points)))
        return out

    def point(self, p):
        name = el("strong", self.join["name"], self.labels["colon"])
        return el("div", el("h2", *self.told(p["title"])), el("p", name, *self.told(p["text"])),
                  self.lead("yours", p.get("yours")))

    def unit(self, u):
        label, by_id, task = self.labels, {s["id"]: s for s in u["sentences"]}, u["task"]
        scene = [by_id[i] for i in u["scene"]["lines"]]
        can_do = [label["colon"], *self.told(u["can_do"])] if u["can_do"] else []
        out = [el("h1", self.name(u["unit"]), *can_do)]
        if u["state"] in ("draft", "checked"):
            out += [el("p", el("em", label["unread"]))]
        if scene:
            out += [el("h2", label["dialogue"]), el("p", label["read_first"]), *map(self.line, scene),
                    el("h2", label["meaning"]), *map(self.meaning, scene)]
        if u["words"]:
            out += [el("h2", label["words"]), self.words(u["words"])]
        if u["patterns"]:
            out += [el("h2", label["patterns"])]
        for p in u["patterns"]:
            form = self.form(p["form"])
            out += [el("h3", *self.told(p["title"])) if p.get("title") else el("h3", *form),
                    el("p", el("strong", *form), kind="form"), el("p", *self.told(p.get("text"))),
                    self.lead("yours", p.get("yours")), *[self.meaning(by_id[i]) for i in p["examples"] if i in by_id]]
        if u.get("contrast"):
            out += [el("h2", label["contrast"])]
        for x in u.get("contrast", ()):
            pair = [el("li", el("strong", label[k], label["colon"]), self.t(x[f])) for k, f in
                    (("not", "learner_says"), ("say", "say")) if x.get(f)]
            out += [el("p", *self.told(x["because"])), el("ul", *pair) if pair else None]
        sound = next((x for x in self.join["sounds"] if x["id"] == u.get("sound")), None)
        if sound:
            out += [el("h2", label["sound"]), self.sound(sound)]
        if u["questions"]:
            out += [el("h2", label["practice"]), el("p", label["write_answer"]),
                    el("ol", *[el("li", *self.told(q["situation"])) for q in u["questions"]])]
        if u.get("story"):
            story = [by_id[i] for i in u["story"]["lines"]]
            out += [el("h2", label["story"], label["colon"], self.t(u["story"]["title"])), *map(self.line, story),
                    el("h3", label["meaning"]), *[el("p", *self.told(s["meaning"]), kind="meaning") for s in story]]
        if task.get("card"):
            out += [el("h2", label["task"]), el("p", *self.told(task["card"])),
                    el("ul", *[el("li", *self.told(g)) for g in task["goals"]]),
                    self.lead("partner", task.get("partner"))]
        for i, talk in enumerate(task.get("model", ()), 1):
            out += [el("h3", label["example"], f" {i}" if len(task["model"]) > 1 else None),
                    *[self.line(by_id[s]) for s in talk]]
        if u.get("culture"):
            out += [el("h2", label["culture"]), el("p", *self.told(u["culture"]))]
        return el("section", *out)

    def name(self, unit):
        level, number = unit.split("-u")
        return self.labels["unit"].format(level=level.upper(), n=int(number))

    def words(self, words):
        readings = [r for r in self.join["readings"] if any(r in w.get("readings", {}) for w in words)]
        head = [self.labels["word"], *[self.join["readings"][r] for r in readings], self.labels["meaning"]]
        none = {"name": self.labels["name"]}
        rows = [el("tr", el("th", self.t(w["text"]), scope="row"),
                   *[el("td", self.t(w.get("readings", {}).get(r, ""))) for r in readings],
                   el("td", "; ".join(w["meanings"]) or none.get(w["kind"], "…"))) for w in words]
        return el("table", el("thead", el("tr", *[el("th", h, scope="col") for h in head])), el("tbody", *rows))

    def key(self):
        """The model answer of each question, and the mistakes that the course knows, with the reason."""
        out = [el("h1", self.labels["key"])]
        for u in self.join["units"]:
            by_id, items = {s["id"]: s for s in u["sentences"]}, []
            for q in u["questions"]:
                right = next(x["answers"] for x in q["lines"] if x["kind"] == "right")
                answer = self.sentence(by_id[q["of"]]) if q["of"] in by_id else self.t(min(right, key=len))
                wrong = [el("p", self.labels["not"], self.labels["colon"], self.t(min(x["answers"], key=len)), ". ",
                            *self.told(x["text"])) for x in q["lines"] if x["kind"] == "mistake" and x.get("text")]
                items.append(el("li", el("p", answer), *wrong))
            if items:
                out += [el("h2", self.name(u["unit"])), el("ol", *items)]
        return el("section", *out) if len(out) > 1 else None


def labels_of(path=None):
    """The words of the program itself, in English or in the language of a file with labels."""
    words = json.loads((HERE / "labels.json").read_text(encoding="utf-8"))
    own = load(path) if path else {}
    unknown = set(own) - set(words)
    if unknown:
        raise BookError(f"{path} has labels that no book uses: {', '.join(sorted(unknown))}")
    return words | own


def scripts_of(courses):
    files = {c: p["files"].get("language") for c, p in courses.languages.items()}
    return {c: f.data["script"] for c, f in files.items() if f and f.data}


def licence_of(course, words, main):
    """The licence of a course. When its language has a licence of its own, a second sentence says so."""
    if "licence" not in course:
        return main
    own = words["licence_language"].format(language=course["name"], licence=course["licence"])
    return f"{main}{'' if not main or main.endswith('。') else ' '}{own}"


def make(courses, code=None, folder=None, labels=None, edition="", date=""):
    """The book of a pair, the book of a folder with chapters, or both in one book."""
    if not code and not folder:
        raise BookError("a book needs a pair, as `ko-from-en`, or a folder with chapters: `--text FOLDER`")
    words = labels_of(labels)
    info, text = chapters(folder) if folder else ({}, [])
    scripts = scripts_of(courses) | info.get("scripts", {})
    for chapter in text:
        mark(chapter, {c for c, script in scripts.items() if script == scripts.get(info["language"], "Latn")})
    missing, states = 0, [info["state"]] if info else []
    if code:
        course = CourseBook(courses, code, words)
        c = course.join
        if info and info["language"] != c["source"]:
            raise BookError(f"the chapters are in `{info['language']}`, and the learner reads `{c['source']}`")
        info = {"name": code, "title": c["title"], "about": c["about"], "language": c["source"],
                "licence": licence_of(c, words, words["licence"])} | info
        own_title = None if c["own_name"] in info["title"] else Node("span", [c["own_name"]], {"lang": c["target"]})
        states += [c["state"], *[u["state"] for u in c["units"]]]
        text = [*text, *course.front(), *map(course.unit, c["units"]), course.key()]
        missing = len(c["missing"])
    else:
        own_title = None
    for name in ("name", "title"):
        if name not in info:
            raise BookError(f"{folder / 'book.yaml'} has no `{name}`")
    book = Book(info["name"], info["title"], info["language"], scripts, words, lowest(states), own_title,
                info.get("about", ""), info.get("licence", words["licence"]), edition, date, missing,
                [c for c in text if c])
    if not book.chapters:
        raise BookError(f"the book {book.name} has no chapters")
    return book


def used(book):
    """The languages of the book, the language of the learner first."""
    found = [book.language]

    def walk(node):
        if isinstance(node, Node):
            if node.tag == "span" and node.attrs["lang"] not in found:
                found.append(node.attrs["lang"])
            for x in node.children:
                walk(x)
    for x in (book.own_title, *book.chapters):
        walk(x)
    return found


def front(book):
    """The first page: the title, the state and the edition."""
    label, missing = book.labels, book.missing
    return [el("p", book.about) if book.about else None,
            el("p", el("strong", label["state"], label["colon"]), label[book.state], kind="state"),
            el("p", label["missing"].format(n=missing)) if missing else None,
            el("p", label["edition"].format(edition=book.edition), f", {book.date}" if book.date else None)
            if book.edition else None,
            el("p", book.licence) if book.licence else None]
