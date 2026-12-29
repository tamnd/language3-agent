"""Write a deck for Anki as a package, with the standard library only.

The package has the format that Anki writes with the option "Support older Anki versions": a ZIP file with a database
of SQLite, a list of the media, and the media. Each version of Anki reads it. The newer format needs two more libraries.

Anki finds a note again by its `guid`, a note type by its id, its fields and its templates, and a deck by its name. So
these stay the same for ever: a change of them would make new notes, and the learner would start again. Anki takes the
new text of a note only when its time `mod` is later than the time of the note that the learner has.
"""

import hashlib
import io
import json
import sqlite3
import zipfile

from .book import el
from .export import ExportError

FIELDS = ("Id", "Text", "Shown", "Reading", "Meaning", "Gloss", "Sound", "State", "Credits")
END = """
{{#Reading}}<div class="more">{{Reading}}</div>{{/Reading}}
{{#Gloss}}<div class="more">{{Gloss}}</div>{{/Gloss}}
{{#State}}<div class="state">{{State}}</div>{{/State}}
<div class="credits">{{Credits}}</div>"""
# The time of the last change of CARDS and CSS, in seconds. Make it later with each change: Anki takes the new look only
# then. It is not the date of the deck, so a learner who changes the look of the cards keeps it.
LOOK = 1798502400     # 2026-12-29
CARDS = (
    ("Understand", '<div class="text">{{Shown}}</div>\n{{Sound}}',
     '{{FrontSide}}\n<hr id="answer">\n<div class="meaning">{{Meaning}}</div>' + END),
    ("Say", '<div class="meaning">{{Meaning}}</div>',
     '{{FrontSide}}\n<hr id="answer">\n<div class="text">{{Shown}}</div>\n{{Sound}}' + END),
)
CSS = """.card { font-family: sans-serif; font-size: 20px; line-height: 1.6; text-align: center; }
.text { font-size: 32px; } .text rt { font-size: 0.5em; }
.more { margin-top: 0.5em; }
.state { border: 1px solid; display: inline-block; font-size: 14px; margin-top: 1em; padding: 0.3em 0.6em; }
.credits { font-size: 12px; margin-top: 1em; opacity: 0.7; }
"""
TABLES = """
create table col (id integer primary key, crt integer not null, mod integer not null, scm integer not null,
  ver integer not null, dty integer not null, usn integer not null, ls integer not null, conf text not null,
  models text not null, decks text not null, dconf text not null, tags text not null);
create table notes (id integer primary key, guid text not null, mid integer not null, mod integer not null,
  usn integer not null, tags text not null, flds text not null, sfld integer not null, csum integer not null,
  flags integer not null, data text not null);
create table cards (id integer primary key, nid integer not null, did integer not null, ord integer not null,
  mod integer not null, usn integer not null, type integer not null, queue integer not null, due integer not null,
  ivl integer not null, factor integer not null, reps integer not null, lapses integer not null,
  left integer not null, odue integer not null, odid integer not null, flags integer not null, data text not null);
create table revlog (id integer primary key, cid integer not null, usn integer not null, ease integer not null,
  ivl integer not null, lastIvl integer not null, factor integer not null, time integer not null,
  type integer not null);
create table graves (usn integer not null, oid integer not null, type integer not null);
create index ix_notes_usn on notes (usn);
create index ix_notes_csum on notes (csum);
create index ix_cards_usn on cards (usn);
create index ix_cards_nid on cards (nid);
create index ix_cards_sched on cards (did, queue, due);
create index ix_revlog_usn on revlog (usn);
create index ix_revlog_cid on revlog (cid);
"""


def digest(name):
    return hashlib.sha256(f"lhb/{name}".encode()).hexdigest()


def number(name, used=None):
    """An id from a name. An id in Anki is a time in milliseconds, so it stays between the years 2001 and 2020."""
    n = 10 ** 12 + int(digest(name), 16) % (6 * 10 ** 11)
    while used is not None and n in used:
        n += 1
    if used is not None:
        used.add(n)
    return n


def model():
    fields = [{"name": name, "ord": i, "sticky": False, "rtl": False, "font": "Arial", "size": 20,
               "id": number(f"field/{name}")} for i, name in enumerate(FIELDS)]
    cards = [{"name": name, "ord": i, "qfmt": front, "afmt": back, "bqfmt": "", "bafmt": "", "did": None,
              "id": number(f"template/{name}")} for i, (name, front, back) in enumerate(CARDS)]
    return {"id": number("model"), "name": "Language 3.0", "type": 0, "mod": LOOK, "usn": -1,
            "sortf": FIELDS.index("Text"), "did": None, "tmpls": cards, "flds": fields, "css": CSS, "latexPre": "",
            "latexPost": "", "latexsvg": False, "req": [[i, "any", [FIELDS.index(name)]] for i, name in
                                                        enumerate(("Shown", "Meaning"))]}


def deck(name, id, mod, about=""):
    return {"id": id, "mod": mod, "name": name, "usn": -1, "lrnToday": [0, 0], "revToday": [0, 0],
            "newToday": [0, 0], "timeToday": [0, 0], "collapsed": False, "browserCollapsed": False, "desc": about,
            "dyn": 0, "conf": 1, "extendNew": 0, "extendRev": 0}


OPTIONS = {"id": 1, "mod": 0, "name": "Default", "usn": 0, "maxTaken": 60, "autoplay": True, "timer": 0,
           "replayq": True,
           "new": {"bury": False, "delays": [1, 10], "initialFactor": 2500, "ints": [1, 4, 0], "order": 1,
                   "perDay": 20},
           "rev": {"bury": False, "ease4": 1.3, "ivlFct": 1, "maxIvl": 36500, "perDay": 200, "hardFactor": 1.2},
           "lapse": {"delays": [10], "leechAction": 1, "leechFails": 8, "minInt": 1, "mult": 0}}


def about(export, items):
    """The description of the deck: what it is, its state, and the credits of all its items."""
    course, unread = export.course.join, any(export.note(x) for x in items)
    credits = dict.fromkeys(x for item in items for x in item.credits)
    lines = [course["title"], course["about"], export.labels["unread_deck"] if unread else "", *credits]
    return "\n".join(export.html(export.source, line) for line in lines if line)


def values(export, item):
    """The fields of a note, in the order of FIELDS."""
    course, learner, goal = export.course, export.source, export.target
    names, colon = course.join["readings"], export.labels["colon"]
    readings = [el("div", names[r], colon, course.t(text)) for r, text in item.readings.items()]
    return [export.safe(item.id), export.safe(item.text), export.html(goal, item.shown),
            export.html(learner, *readings) if readings else "", export.html(learner, *item.meaning),
            export.html(learner, item.gloss) if item.gloss else "",
            "".join(f"[sound:{c.file}]" for c in item.clips),
            export.html(learner, export.note(item)) if export.note(item) else "",
            export.html(learner, *[el("div", x) for x in item.credits])]


def database(export, items, mod):
    """The bytes of the collection: one deck, one note type, a note for each item and two cards for each note."""
    used, home, kind = set(), number(f"deck/{export.code}"), model()
    decks = {str(d["id"]): d for d in (deck("Default", 1, 0),
                                       deck(f"Language 3.0: {export.code}", home, mod, about(export, items)))}
    db = sqlite3.connect(":memory:")
    db.executescript("pragma secure_delete = on; pragma page_size = 4096; pragma encoding = 'UTF-8';" + TABLES)
    parts = ({}, {str(kind["id"]): kind}, decks, {"1": OPTIONS}, {})
    db.execute("insert into col values (1, ?, ?, ?, 11, 0, 0, 0, ?, ?, ?, ?, ?)",
               (mod, mod * 1000, mod * 1000, *[json.dumps(x, ensure_ascii=False) for x in parts]))
    for place, item in enumerate(items, 1):
        name = f"{export.code}/{item.id}"
        note = number(f"note/{name}", used)
        first = int(hashlib.sha1(item.id.encode()).hexdigest()[:8], 16)
        db.execute("insert into notes values (?, ?, ?, ?, -1, ?, ?, ?, ?, 0, '')",
                   (note, digest(f"guid/{name}")[:20], kind["id"], mod, f" {item.unit} {item.kind} ",
                    "\x1f".join(values(export, item)), item.text, first))
        for i, (card, _, _) in enumerate(CARDS):
            db.execute("insert into cards values (?, ?, ?, ?, ?, -1, 0, 0, ?, 0, 0, 0, 0, 0, 0, 0, 0, '')",
                       (number(f"card/{name}/{card}", used), note, home, i, mod, place))
    db.commit()
    db.execute("vacuum")        # no rest of an older page stays in the file, so versions of SQLite give the same bytes
    data = bytearray(db.serialize())
    db.close()
    data[96:100] = bytes(4)     # the version of SQLite that wrote the file; no program needs it
    return bytes(data)


def package(export, mod):
    """The bytes of the deck and the number of its notes. An item with no meaning makes no card."""
    items = [x for x in export.items if x.meaning]
    if not items:
        raise ExportError(f"{export.code}: no word and no sentence has a meaning yet, so there is no card")
    clips = [c for x in items for c in x.clips]
    media = json.dumps({str(i): c.file for i, c in enumerate(clips)})
    files = {"collection.anki2": database(export, items, mod), "media": media.encode(),
             **{str(i): c.data for i, c in enumerate(clips)}}
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:
        for name, data in files.items():
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.create_system, info.external_attr = 3, 0o644 << 16     # the same on each computer
            z.writestr(info, data)
    return out.getvalue(), len(items)
