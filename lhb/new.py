"""Make the files of a new language, a new unit, a new topic and new texts. A second run adds only what is missing."""

import json
import re

from .check import check
from .data import Courses, load
from .join import join
from .scripts import first_values

CODE = r"[a-z]{2,3}(?:-[a-z0-9]+)*"
LEVEL_UNITS = 20


class NewError(ValueError):
    pass


def quoted(text):
    """A text as one YAML value."""
    return json.dumps(text, ensure_ascii=False)


def write(root, path, text, log):
    target = root / path
    if target.exists():
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    log.append(f"new      {path}")


def language(root, code, name="", english="", iso="", script="Latn"):
    """The folder of a language."""
    if not re.fullmatch(CODE, code):
        raise NewError(f"`{code}` is not a code of a language, as `ko` or `yue`")
    log, folder = [], f"languages/{code}"
    if not (root / folder / "language.yaml").exists():
        missing = [n for n, v in (("--name", name), ("--english", english), ("--iso", iso)) if not v]
        if missing:
            raise NewError(f"a new language needs {', '.join(missing)}")
        v = first_values(script)
        letters = f"{{blocks: [{', '.join(v['blocks'])}]}}" if v["blocks"] else '{chars: "?"}'
        write(root, f"{folder}/language.yaml", f"""\
# The rules of the language. Each field is explained in docs/add-a-language.md.
# The program chose the first values from the script {script}. Look at each line and correct it.
schema: 1
code: {quoted(code)}
name: {{own: {quoted(name)}, en: {quoted(english)}}}
iso639_3: {quoted(iso)}
script: {script}
direction: {v['direction']}
spaces: {v['spaces']}
letters: {letters}
fold: {v['fold']}
case: {v['case']}
typo_from: {v['typo_from']}
varieties: {{main: "?"}}
# How the language does each point of core/points.yaml. Choose one of the values in the comment.
grammar: {{}}
# The sounds from core/points.yaml that people already know when they speak this language.
has_sounds: []
state: draft
""", log)
    points = Courses(root).points
    if points:
        fill(root, f"{folder}/language.yaml", {"grammar": {
            p: f"{d['about']} {', '.join(d['values'])}" for p, d in points.data["grammar"].items()}}, log, "?")
    write(root, f"{folder}/sounds.yaml", """\
# The differences that a learner must hear. Add one entry for each of them.
schema: 1
state: draft
contrasts: []
""", log)
    units = "".join(f'  - {{id: a1-u{i:02d}, can_do: "?"}}\n' for i in range(1, LEVEL_UNITS + 1))
    write(root, f"{folder}/plan.yaml", f"""\
# What a learner can do after each unit, in English, after the words "I can".
schema: 1
state: draft
units:
{units}""", log)
    return log


def texts(root, code):
    """The texts for learners who speak a language: one empty text for each id of the core. They serve all pairs."""
    if not (root / f"languages/{code}/language.yaml").exists():
        raise NewError(f"languages/{code} does not exist: run `lhb new language {code}` first")
    log, folder = [], f"languages/{code}/texts"
    courses = Courses(root)
    write(root, f"{folder}/course.yaml", """\
# The title of each course. `{language}` stands for the name of the language that the learner chooses.
schema: 1
state: draft
title: "{language}"
about: "?"
names: {}
""", log)
    found = {c: p["files"]["language"].data for c, p in courses.languages.items() if "language" in p["files"]}
    names = {c: d["name"]["en"] for c, d in found.items()}
    fill(root, f"{folder}/course.yaml", {"names": names}, log)
    if courses.points:
        grammar = courses.points.data["grammar"]
        write(root, f"{folder}/points.yaml", HEAD + """\
schema: 1
state: draft
titles: {}
grammar: {}
sounds: {}
notes: {}
""", log)
        fill(root, f"{folder}/points.yaml", {
            "titles": {p: d["about"] for p, d in grammar.items()},
            "grammar": {f"{p}.{v}": text for p, d in grammar.items() for v, text in d["values"].items()},
            "sounds": courses.points.data["sounds"], "notes": courses.points.data["notes"],
            "terms": courses.points.data.get("terms", {})}, log)
    for name, file in courses.topics.items():
        d = file.data
        task = d.get("task")
        head = f'can_do: ""  # {d["can_do"]}\n' if d.get("can_do") else ""
        if task:
            head += f'task:\n  card: ""  # {task["card"]}\n  goals:\n'
            head += "".join(f'    - ""  # {g}\n' for g in task["goals"])
            head += f'  partner: ""  # {task["partner"]}\n' if task.get("partner") else ""
        write(root, f"{folder}/topics/{name}.yaml", f"{HEAD}schema: 1\ntopic: {name}\nstate: draft\n{head}", log)
        fill(root, f"{folder}/topics/{name}.yaml", {g: d.get(g, {}) for g in ("ideas", "messages", "situations")}, log)
    return log


def topic(root, name):
    """A topic of the core: what people do and say, for all languages."""
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name):
        raise NewError(f"`{name}` is not a name of a topic, as `order-food`")
    log = []
    write(root, "core/points.yaml", "schema: 1\ngrammar: {}\nsounds: {}\nnotes: {}\nterms: {}\n", log)
    write(root, f"core/topics/{name}.yaml", f"""\
# These texts are for writers. The learner reads the texts in languages/<code>/texts/topics/{name}.yaml.
schema: 1
topic: {name}
can_do: "?"
ideas: {{}}
messages: {{}}
situations: {{}}
""", log)
    return log


def unit(root, code, name):
    """One unit of a language. All learners use it, so there is no file for a pair."""
    plan = root / f"languages/{code}/plan.yaml"
    if not plan.exists():
        raise NewError(f"languages/{code}/plan.yaml does not exist: run `lhb new language {code}` first")
    entry = next((u for u in load(plan)["units"] if u["id"] == name), None)
    if not entry:
        raise NewError(f"the unit {name} is not in {plan.relative_to(root)}: add it to the plan first")
    log = []
    patterns = "".join(f"\n#   {p}" for p in entry.get("patterns", ())) or " no patterns yet"
    topic_line = f"topic: {entry['topic']}\n" if entry.get("topic") else ""
    write(root, f"languages/{code}/units/{name}.yaml", f"""\
# I can {entry['can_do']}.
# The patterns in the plan:{patterns}
schema: 1
unit: {name}
{topic_line}state: draft
words: []
patterns: []
sentences: []
scene: {{lines: []}}
questions: []
""", log)
    return log


HEAD = "# Write each text in the language of the learner. The comment tells you what the text says.\n"


def fill(root, path, groups, log, empty=""):
    """Add one empty text for each id that a file does not have yet."""
    file = root / path
    text, have, added = file.read_text(encoding="utf-8"), load(file), 0
    for group, wanted in groups.items():
        extra = [f'  {k}: "{empty}"  # {" ".join(v.split())}\n' for k, v in wanted.items()
                 if k not in (have.get(group) or {})]
        text = insert(text, group, extra)
        added += len(extra)
    if added:
        file.write_text(text, encoding="utf-8")
        log.append(f"added    {path}: {added} {'values to choose' if empty else 'texts to write'}")


def insert(text, group, extra):
    """Put lines at the end of a group and leave all other lines as they are."""
    if not extra:
        return text
    lines = text.splitlines(keepends=True)
    start = next((i for i, line in enumerate(lines) if re.match(rf"{group}:", line)), None)
    if start is None:
        return text.rstrip("\n") + f"\n{group}:\n" + "".join(extra)
    if re.match(rf"{group}:\s*\{{\s*\}}", lines[start]):
        lines[start] = f"{group}:\n"
    elif not re.match(rf"{group}:\s*(#.*)?$", lines[start]):
        raise NewError(f"write each record of `{group}` on its own line, so that new records can be added")
    end = start + 1
    while end < len(lines) and (not lines[end].strip() or lines[end][0] in " #"):
        end += 1
    while end > start + 1 and (not lines[end - 1].strip() or lines[end - 1][0] == "#"):
        end -= 1
    return "".join([*lines[:end], *extra, *lines[end:]])


# What is there, and what comes next

def status(root, only=()):
    """For each language: the parts that exist and the next step."""
    courses = Courses(root)
    errors = [p.where for p in check(courses) if p.level == "error"]
    out = []
    for code, part in courses.languages.items():
        if only and code not in only:
            continue
        files = part["files"]
        if not all(k in files and files[k].data for k in ("language", "sounds", "plan")):
            out.append(f"{code}: files are missing. Next: run `lhb new language {code}`")
            continue
        if any(e.startswith((f"languages/{code}/", "core/", "shared/")) for e in errors):
            out.append(f"{code}: the files have errors. Next: run `lhb check {code}` and correct the errors")
            continue
        info, plan = files["language"].data, files["plan"].data["units"]
        open_fields = [k for k, v in info.items() if "?" in (v.values() if isinstance(v, dict) else [v])]
        planned = [u for u in plan if u["can_do"] != "?"]
        sounds = files["sounds"].data["contrasts"]
        units = {u: f.data for u, f in part["units"].items() if f.data}
        out.append(f"{code}: {info['name']['en']}, {len(sounds)} sounds, {len(planned)} of {len(plan)} units planned, "
                   f"{len(units)} units written")
        for name, u in units.items():
            out.append(f"  {name}: {u['state']}, {len(u['words'])} words, {len(u['sentences'])} sentences, "
                       f"{len(u.get('questions', ()))} questions")
            others = [d for c, p in courses.languages.items() if c != code for d in p["units"].values() if d.data]
            if others and u["sentences"]:
                parts = []
                for group, own in used(u).items():
                    all_others = set().union(*(used(d.data)[group] for d in others))
                    parts.append(f"{len(own & all_others)} of {len(own)} {group}")
                out.append(f"    shared with other languages: {', '.join(parts)}")
        sources = [s for s in courses.sources() if s != code]
        ready = []
        for source in sources if units and not errors else ():
            missing = join(courses, f"{code}-from-{source}")["missing"]
            ready.append(f"{source} ({len(missing)} texts missing)" if missing else source)
        if ready:
            out.append(f"  for learners who speak: {', '.join(ready)}")
        if code in courses.sources():
            files = [f.data for f in (*part["texts"].values(), *part["topics"].values()) if f.data]
            out.append(f"  texts for its own speakers: {sum(count_empty(d) for d in files)} are empty")
        out.append(f"  Next: {next_step(code, info, open_fields, sounds, planned, units, ready)}")
    return out


def used(unit):
    """The ids of the core that a unit points to."""
    return {"messages": {s["says"] for s in unit["sentences"] if s.get("says")},
            "ideas": {i for w in unit["words"] for i in w.get("means", ())}}


def count_empty(d):
    if isinstance(d, dict):
        return sum(map(count_empty, d.values()))
    return sum(map(count_empty, d)) if isinstance(d, list) else d in ("", "?")


def next_step(code, info, open_fields, sounds, planned, units, ready):
    folder = f"languages/{code}"
    if open_fields:
        return f"write {', '.join(f'`{f}`' for f in open_fields)} in {folder}/language.yaml in the place of `?`"
    if not sounds:
        return f"add the sounds that need practice to {folder}/sounds.yaml"
    if not planned:
        return f"write what a learner can do after each unit in {folder}/plan.yaml"
    if not units:
        return f"run `lhb new unit {code} {planned[0]['id']}`"
    for name, u in units.items():
        if not u["sentences"]:
            return f"write the words, the patterns, the sentences and the questions in {folder}/units/{name}.yaml"
    if not ready:
        return "run `lhb new texts en`, or use another language that your learners speak"
    drafts = [n for n, u in units.items() if u["state"] == "draft"]
    if drafts:
        return f"run `lhb check {code}`, correct the errors, and change the state of {drafts[0]} to `checked`"
    waiting = [n for n, u in units.items() if u["state"] == "checked"]
    if waiting:
        reader = "an expert" if info.get("read_by") == "expert" else "a native reader"
        return f"ask {reader} to read {waiting[0]}"
    rest = [u["id"] for u in planned if u["id"] not in units]
    return f"run `lhb new unit {code} {rest[0]}`" if rest else "all planned units are written"
