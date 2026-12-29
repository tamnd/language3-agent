"""Export the course of a pair: a deck for Anki, and a table as CSV.

The two files have the same items: each word and each sentence of the course, with its reading, its meaning, its clips,
its state and its credits. The same input gives the same bytes.
"""

import csv
import hashlib
import io
import re
import subprocess
from dataclasses import dataclass, field

from .book import Book, CourseBook, el, labels_of, licence_of, scripts_of
from .epub import html, plain
from .join import lowest
from .pack import licence, ready, records

# A spreadsheet reads a cell that starts with one of these signs as a formula. The wide forms count as well.
FORMULA = re.compile(r"'*[=+\-@\t\r\n＝＋－＠]")


class ExportError(ValueError):
    pass


@dataclass
class Clip:
    file: str           # the name of the file; it has the id of the item and the voice
    place: str          # the path in the folder with the clips
    data: bytes
    credit: str


@dataclass
class Item:
    id: str
    unit: str
    kind: str           # `word` or `sentence`
    text: str
    shown: object       # the node with the reading above the text
    readings: dict      # {id of the reading: text}
    meaning: list       # nodes in the language of the learner; empty when the course has no meaning
    gloss: str
    state: str
    credits: list
    clips: list = field(default_factory=list)


class Export:
    def __init__(self, courses, code, audio=None, labels=None):
        self.labels, self.audio, self.code = labels_of(labels), audio, code
        self.course = CourseBook(courses, code, self.labels)
        c = self.course.join
        self.target, self.source = c["target"], c["source"]
        languages = {x: courses.languages[x]["files"]["language"].data for x in (self.target, self.source)}
        self.directions = {x: d["direction"] for x, d in languages.items()}
        self.state = lowest([c["state"], *[u["state"] for u in c["units"]]])
        self.book = Book(code, c["title"], self.source, scripts_of(courses), self.labels, self.state)
        name, _ = licence(courses.root)
        self.licence = licence_of(c, self.labels, self.labels["licence"] or name or self.labels["no_licence"])
        self.items = [x for u in c["units"] for x in self.unit(u)]
        if not self.items:
            raise ExportError(f"{code}: the course has no words and no sentences yet")

    def unit(self, u):
        clips, out = self.clips(u["unit"]), []
        for kind, x in [*(("word", w) for w in u["words"]), *(("sentence", s) for s in u["sentences"])]:
            word = kind == "word"
            readings = {r: t if word else " ".join(t) for r, t in x.get("readings", {}).items()}
            if word:
                meaning, gloss = ["; ".join(x["meanings"])] if x["meanings"] else [], ""
            else:
                meaning = self.course.told(x["meaning"]) if x["meaning"] else []
                gloss = " · ".join(x["gloss"]) if len(x["gloss"]) > 1 and all(x["gloss"]) else ""
            shown = self.course.word(x) if word else self.course.sentence(x)
            credit = " · ".join(x[k] for k in ("credit", "source", "licence") if x.get(k))
            item = Item(x["id"], u["unit"], kind, x["text"], shown, readings, meaning, gloss, u["state"],
                        [self.licence, *([credit] if credit else [])])
            for record, clip in clips:
                if record["id"] != f"{x['id']}-{record['voice']}":
                    continue
                if record["text"] != x["text"]:
                    raise ExportError(f"the clip `{record['id']}` says \"{record['text']}\", and the course has "
                                      f"\"{x['text']}\": make the clip again")
                item.clips.append(clip)
            item.credits += dict.fromkeys(c.credit for c in item.clips)
            out.append(item)
        return out

    def clips(self, unit):
        """The clips of a unit with their records. A unit with no folder has no clips yet."""
        folder = self.audio / self.target / unit if self.audio else None
        if not folder or not folder.is_dir():
            return []
        where, found = records(folder, self.target)
        out = []
        for r, path in found:
            data = path.read_bytes()
            if hashlib.sha256(data).hexdigest() != r["sha256"]:
                raise ExportError(f"{where}: the clip `{r['id']}` is not the file that its record describes")
            maker = [r["voice"], r.get("engine"), r["licence"]]
            credit = self.labels["sound"] + self.labels["colon"] + " · ".join(x for x in maker if x)
            out.append((r, Clip(path.name, f"{where}/{path.name}", data, credit)))
        return out

    def note(self, item):
        """What a learner must know about the state of an item: no person has read it."""
        return "" if ready(item.state) else self.labels["unread"]

    def html(self, language, *nodes):
        """A block of HTML in one language."""
        return self.safe(el("div", *nodes, lang=language, dir=self.directions[language]))

    def safe(self, node):
        """HTML for a field. No text of the course can be HTML, or a command of Anki such as `[sound:x]`."""
        text = re.sub(r"[\x00-\x1f]+", " ", html(self.book, node)).strip()
        return text.replace("[", "&#91;").replace("]", "&#93;")


def cell(text):
    """A cell that no spreadsheet runs: a `'` stands before a sign that starts a formula."""
    return f"'{text}" if FORMULA.match(text) else text


def table(export):
    """The bytes of the CSV file. The mark at its start tells a spreadsheet that the text is UTF-8."""
    names = list(export.course.join["readings"])
    rows = [["id", "unit", "kind", "text", *names, "meaning", "gloss", "sound", "state", "note", "credits"]]
    for x in export.items:
        rows.append([x.id, x.unit, x.kind, x.text, *[x.readings.get(r, "") for r in names],
                     "".join(map(plain, x.meaning)), x.gloss, " ".join(c.place for c in x.clips), x.state,
                     export.note(x), " | ".join(x.credits)])
    out = io.StringIO()
    csv.writer(out, quoting=csv.QUOTE_ALL).writerows([[cell(c) for c in row] for row in rows])
    return out.getvalue().encode("utf-8-sig")


def changed(root):
    """The time of the last commit in the folder of the courses, in seconds. The same commit gives the same deck."""
    try:
        done = subprocess.run(["git", "-C", str(root), "log", "-1", "--format=%ct", "--", "."], capture_output=True,
                              text=True, check=True)
        return int(done.stdout)
    except (OSError, subprocess.CalledProcessError, ValueError):
        raise ExportError("the deck needs the date of the course, and git does not know it: "
                          "write --date, as `--date 2027-01-31`") from None
