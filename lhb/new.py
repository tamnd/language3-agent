"""Make the files of a new language, a new pair and a new unit. A second run adds only what is missing."""

import json
import re

from .data import Courses, load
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
state: draft
""", log)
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


def pair(root, code):
    """The folder of a pair, with one file for each unit that the language has."""
    m = re.fullmatch(f"({CODE}?)-from-({CODE})", code)
    if not m:
        raise NewError(f"`{code}` is not a pair, as `ko-from-en`")
    target, source = m.groups()
    for name in (target, source):
        if not (root / f"languages/{name}/language.yaml").exists():
            raise NewError(f"languages/{name} does not exist: run `lhb new language {name}` first")
    goal, learner = (load(root / f"languages/{n}/language.yaml") for n in (target, source))
    name = goal["name"].get(source, goal["name"]["en"])
    text = {k: v.replace("{language}", name) for k, v in learner.get("course", {}).items()}
    log = []
    write(root, f"pairs/{code}/course.yaml", f"""\
# The texts are for the learner, in the language `{source}`.
schema: 1
pair: {code}
title: {quoted(text.get('title', name))}
about: {quoted(text.get('about', '?'))}
state: draft
""", log)
    for path in sorted((root / f"languages/{target}/units").glob("*.yaml")):
        pair_unit(root, code, path.stem, log)
    return log


def unit(root, code, name):
    """One unit of a language, and its file in each pair of the language."""
    plan = root / f"languages/{code}/plan.yaml"
    if not plan.exists():
        raise NewError(f"languages/{code}/plan.yaml does not exist: run `lhb new language {code}` first")
    entry = next((u for u in load(plan)["units"] if u["id"] == name), None)
    if not entry:
        raise NewError(f"the unit {name} is not in {plan.relative_to(root)}: add it to the plan first")
    log = []
    patterns = "".join(f"\n#   {p}" for p in entry.get("patterns", ())) or " no patterns yet"
    write(root, f"languages/{code}/units/{name}.yaml", f"""\
# I can {entry['can_do']}.
# The patterns in the plan:{patterns}
schema: 1
unit: {name}
state: draft
words: []
patterns: []
sentences: []
scene: {{lines: []}}
""", log)
    for folder in sorted((root / "pairs").glob(f"{code}-from-*")):
        pair_unit(root, folder.name, name, log)
    return log


# The file of a unit in a pair: one empty text for each record of the language

def pair_unit(root, code, name, log):
    target = code.split("-from-")[0]
    base = load(root / f"languages/{target}/units/{name}.yaml")
    path = f"pairs/{code}/units/{name}.yaml"
    write(root, path, f"""\
# Write the text for each id in the language of the learner. The comment shows the text of the target language.
schema: 1
unit: {name}
state: draft
can_do: ""
words: {{}}
patterns: {{}}
sentences: {{}}
""", log)
    file = root / path
    text = file.read_text(encoding="utf-8")
    have = load(file)
    lines = {
        "words": {w["id"]: f'  {w["id"]}: ""  # {w["text"]}\n' for w in base["words"]},
        "patterns": {p["id"]: f'  {p["id"]}: {{title: "", text: ""}}  # {p["form"]}\n' for p in base["patterns"]},
        "sentences": {s["id"]: f'  {s["id"]}: {{meaning: ""}}  # {s["text"]}\n' for s in base["sentences"]},
    }
    added = 0
    for group, wanted in lines.items():
        extra = [line for record, line in wanted.items() if record not in (have.get(group) or {})]
        text = insert(text, group, extra)
        added += len(extra)
    if added:
        file.write_text(text, encoding="utf-8")
        log.append(f"added    {path}: {added} records to write")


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
    out = []
    for code, part in courses.languages.items():
        if only and code not in only:
            continue
        files = part["files"]
        if not all(k in files and files[k].data for k in ("language", "sounds", "plan")):
            out.append(f"{code}: files are missing. Next: run `lhb new language {code}`")
            continue
        info, plan = files["language"].data, files["plan"].data["units"]
        open_fields = [k for k, v in info.items() if "?" in (v.values() if isinstance(v, dict) else [v])]
        planned = [u for u in plan if u["can_do"] != "?"]
        sounds = files["sounds"].data["contrasts"]
        pairs = {n: p for n, p in courses.pairs.items() if n.startswith(f"{code}-from-")}
        units = {u: f.data for u, f in part["units"].items() if f.data}
        out.append(f"{code}: {info['name']['en']}, {len(sounds)} sounds, {len(planned)} of {len(plan)} units planned, "
                   f"{len(units)} units written")
        for name, u in units.items():
            out.append(f"  {name}: {u['state']}, {len(u['words'])} words, {len(u['sentences'])} sentences")
        empty = {}
        for name, p in pairs.items():
            empty[name] = sum(count_empty(f.data) for f in p["units"].values() if f.data)
            out.append(f"  {name}: {len(p['units'])} units, {empty[name]} texts to write")
        out.append(f"  Next: {next_step(code, info, open_fields, sounds, planned, pairs, units, empty)}")
    return out


def count_empty(d):
    texts = [d["can_do"], *d["words"].values()]
    texts += [v for group in ("patterns", "sentences") for r in d[group].values() for k, v in r.items() if k != "gloss"]
    return sum(t == "" for t in texts)


def next_step(code, info, open_fields, sounds, planned, pairs, units, empty):
    folder = f"languages/{code}"
    if open_fields:
        return f"write {', '.join(f'`{f}`' for f in open_fields)} in {folder}/language.yaml in the place of `?`"
    if not sounds:
        return f"add the sounds that need practice to {folder}/sounds.yaml"
    if not planned:
        return f"write what a learner can do after each unit in {folder}/plan.yaml"
    if not pairs:
        return f"run `lhb new pair {code}-from-en`, or another pair"
    if not units:
        return f"run `lhb new unit {code} {planned[0]['id']}`"
    for name, u in units.items():
        if not u["sentences"]:
            return f"write the words, the patterns and the sentences in {folder}/units/{name}.yaml"
    for name, n in empty.items():
        if n:
            return f"write the empty texts in pairs/{name}/units"
    drafts = [n for n, u in units.items() if u["state"] == "draft"]
    if drafts:
        return f"run `lhb check {code}`, correct the errors, and change the state of {drafts[0]} to `checked`"
    waiting = [n for n, u in units.items() if u["state"] == "checked"]
    if waiting:
        reader = "an expert" if info.get("read_by") == "expert" else "a native reader"
        return f"ask {reader} to read {waiting[0]}"
    rest = [u["id"] for u in planned if u["id"] not in units]
    return f"run `lhb new unit {code} {rest[0]}`" if rest else "all planned units are written"
