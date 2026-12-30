"""Packs for offline use: one file with the course of a pair, one file with the audio of each unit, one file with the
strokes of the characters, and an index.

The name of a pack has the hash of its bytes, so a file never changes and an app can keep it. The same input gives the
same bytes on each computer. For this reason no pack is compressed: a web server compresses JSON on the way.
"""

import hashlib
import io
import json
import pathlib
import re
import zipfile

import jsonschema
import yaml

from .check import STATES
from .data import load
from .join import join

SCHEMA = 1
PUBLIC = "read"     # the lowest state of a text in a pack that is not a preview
RECORDS = "records.yaml"
CLIPS = (".m4a", ".mp3", ".opus", ".wav")
RECORD = json.loads((pathlib.Path(__file__).parent / "record.json").read_text(encoding="utf-8"))


class PackError(ValueError):
    pass


def encode(value, **more):
    return (json.dumps(value, ensure_ascii=False, **(more or {"separators": (",", ":")})) + "\n").encode()


def ready(state):
    return STATES.index(state) >= STATES.index(PUBLIC)


def licence(root):
    """What the file LICENSE says: the name of the licence, or None when nobody has chosen one, and the whole text."""
    path = root / "LICENSE"
    if not path.exists():
        return None, None
    text = path.read_text(encoding="utf-8")
    names = re.findall(r"^SPDX-License-Identifier:[ \t]*(\S+)[ \t]*$", text, re.M)
    if len(names) > 1:
        raise PackError("LICENSE has more than one line `SPDX-License-Identifier:`, and a pack has one licence")
    return (names[0] if names else None), text


def course_pack(courses, code, preview=False):
    """The bytes of the course, its licence, and the joined course with only the units that the pack has."""
    course = join(courses, code)
    if not preview:
        goal, learner = courses.languages[course["target"]]["files"], courses.languages[course["source"]]["texts"]
        extra = courses.pairs.get(code, {"files": {}})["files"]
        for file in (goal["language"], goal["sounds"], *learner.values(), *extra.values()):
            if not ready(file.data["state"]):
                raise PackError(f"{file.where}: the state is `{file.data['state']}`, and a pack needs `{PUBLIC}`: "
                                "use --preview for a test")
        names = [u["unit"] for u in course["units"] if ready(u["state"])]
        if not names:
            raise PackError(f"{code}: no unit has the state `{PUBLIC}` yet: use --preview for a test")
        course = join(courses, code, names)
        if course["missing"]:
            raise PackError(f"{code}: {len(course['missing'])} texts are missing: {', '.join(course['missing'][:5])}")
    name, text = licence(courses.root)
    own = course.get("licence", name)
    if "licence" in course:
        # The folder of the language says what the licence is for, and it can have limits and credits, as for Sindarin.
        text = "\n".join(x for x in (text, licence(courses.root / "languages" / course["target"])[1]) if x)
    for unit in course["units"]:
        for x in (*unit["words"], *unit["sentences"]):
            if x.get("licence", own) != own:
                raise PackError(f"{code}: `{x['id']}` has the licence {x['licence']}, and the course has "
                                f"{own or 'no licence yet'}: one pack has one licence")
    value = {"schema": SCHEMA, "preview": preview, "licence": name, "notice": text, "course": course}
    return encode(value), name, course


def listed(folder):
    """What the file with the records says, as a list. The clips are not looked at."""
    where = f"{folder.parent.name}/{folder.name}"
    try:
        # A date in YAML becomes a text again.
        found = json.loads(json.dumps(load(folder / RECORDS), default=str))
        jsonschema.validate(found, RECORD)
    except FileNotFoundError:
        raise PackError(f"{where}: the file {RECORDS} does not exist") from None
    except yaml.YAMLError as e:
        raise PackError(f"{where}/{RECORDS}: {' '.join(str(e).split())}") from None
    except jsonschema.ValidationError as e:
        place = "/".join(map(str, e.absolute_path)) or "the file"
        raise PackError(f"{where}/{RECORDS}: {place}: {e.message[:200]}") from None
    return where, found


def records(folder, language):
    """The records of a folder with audio, in the order of their ids, each with the path of its clip."""
    where, found = listed(folder)
    clips = {}
    for path in sorted(folder.iterdir()):
        if path.suffix in CLIPS and clips.setdefault(path.stem, path) != path:
            raise PackError(f"{where}: `{path.stem}` has more than one clip")
    out = {}
    for r in found:
        name = r["id"]
        if name in out:
            raise PackError(f"{where}: `{name}` has two records")
        if name not in clips:
            raise PackError(f"{where}: `{name}` has a record and no clip")
        if r["lang"] != language:
            raise PackError(f"{where}: `{name}` is a clip of the language `{r['lang']}`")
        bad = [check for check, result in r.get("checks", {}).items() if result == "fail"]
        if bad and not r.get("listener"):
            raise PackError(f"{where}: `{name}` failed a check ({', '.join(bad)}), and the record has no `listener`: "
                            "make the clip again, or let a person hear it")
        out[name] = (r, clips[name])
    if alone := [x for x in clips if x not in out]:
        raise PackError(f"{where}: `{alone[0]}` has a clip and no record")
    return where, [out[name] for name in sorted(out)]


def audio_pack(folder, language, unit):
    """The bytes of the audio of one unit, and its licence: a ZIP file with the clips and `clips.json`."""
    where, found = records(folder, language)
    names = sorted({r["licence"] for r, _ in found})
    if len(names) > 1:
        raise PackError(f"{where}: the clips have different licences ({', '.join(names)}), "
                        "and one pack has one licence")
    files = {}
    for r, path in found:
        files[path.name] = path.read_bytes()
        if hashlib.sha256(files[path.name]).hexdigest() != r["sha256"]:
            raise PackError(f"{where}: the clip `{r['id']}` is not the file that its record describes")
    clips = [{**r, "file": path.name} for r, path in found]
    index = {"schema": SCHEMA, "language": language, "unit": unit, "licence": names[0], "clips": clips}
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:
        for name, data in {"clips.json": encode(index), **files}.items():
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.create_system, info.external_attr = 3, 0o644 << 16     # the same on each computer
            z.writestr(info, data)
    return out.getvalue(), names[0]


def strokes_folder(folder, language):
    """The folder of language3-data that has the strokes of this language, or None when the language needs none."""
    found = []
    for path in sorted(folder.glob("*/source.json")):
        try:
            source = json.loads(path.read_text(encoding="utf-8"))
            if language in source["languages"]:
                found.append((path.parent, source))
        except (ValueError, KeyError, TypeError) as e:
            raise PackError(f"{path}: this is not the record of a source: {type(e).__name__} {e}") from None
    if len(found) > 1:
        raise PackError(f"{folder}: {' and '.join(p.name for p, _ in found)} both have strokes for `{language}`, "
                        "and a language takes them from one source")
    return found[0] if found else None


def strokes_pack(folder, source, language):
    """The bytes of the strokes, with the credit and the full text of the licence, and the licence."""
    texts = {}
    for name in (source["licence_file"], "strokes.jsonl"):
        data = (folder / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != source["files"].get(name):
            raise PackError(f"{folder / name}: this is not the file that source.json describes")
        texts[name] = data.decode()
    about, *characters = map(json.loads, texts["strokes.jsonl"].splitlines())
    return encode({"schema": SCHEMA, "language": language, "licence": about["licence"],
                   "notice": texts[source["licence_file"]], "about": about, "characters": characters}), about["licence"]


def pack(courses, code, audio=None, preview=False, strokes=None):
    """All files for one pair as {name: bytes}. The index is the last one. The second value is the list of its units."""
    files, entries = {}, []

    def add(start, end, data, name, **more):
        digest = hashlib.sha256(data).hexdigest()
        file = f"{start}.{digest[:16]}.{end}"
        files[file] = data
        entries.append({"name": file, **more, "licence": name, "size": len(data), "sha256": digest})

    data, name, course = course_pack(courses, code, preview)
    add(code, "json", data, name, kind="course")
    language, units = course["target"], [u["unit"] for u in course["units"]]
    if audio:
        for unit in units:
            folder = audio / language / unit
            if folder.is_dir():
                add(f"{language}-{unit}", "zip", *audio_pack(folder, language, unit), kind="audio", unit=unit)
    if strokes and (found := strokes_folder(strokes, language)):
        add(f"{language}-strokes", "json", *strokes_pack(*found, language), kind="strokes")
    index = {"schema": SCHEMA, "pair": code, "preview": preview, "files": entries}
    files[f"{code}.index.json"] = encode(index, indent=1)
    return files, units
