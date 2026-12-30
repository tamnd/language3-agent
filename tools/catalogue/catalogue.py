#!/usr/bin/env python3
"""Make the catalogue of all languages: tables in Markdown, and one page with the counts and the rule.

`fetch` downloads the open sources into a folder. `make` reads them and writes the files. No model writes a row.
"""

import argparse
import hashlib
import pathlib
import re
import sys
import urllib.request
from collections import Counter

from languages import (
    AREAS,
    GRAMMARS,
    SIGNED,
    SILENT,
    SPOKEN,
    add_speakers,
    add_waves,
    load,
    order,
    read_json,
    read_plan,
)

HERE = pathlib.Path(__file__).parent
AGENT = {"User-Agent": "source-fetch/1.0"}
LARGEST = 100_000_000           # bytes of one source
RAW = "https://raw.githubusercontent.com"
GLOTTOLOG = f"{RAW}/glottolog/glottolog-cldf/v5.4"
LINGUAMETA = f"{RAW}/google-research/url-nlp/452a21ad3dae5668c06ceeac21ff073e1e40f9be/linguameta"
CLDR = f"{RAW}/unicode-org/cldr-json/49.1.0"
SOURCES = {
    "glottolog-5.4/languages.csv": f"{GLOTTOLOG}/cldf/languages.csv",
    "glottolog-5.4/values.csv": f"{GLOTTOLOG}/cldf/values.csv",
    "glottolog-5.4/LICENSE": f"{GLOTTOLOG}/LICENSE",
    "linguameta/linguameta.tsv": f"{LINGUAMETA}/linguameta.tsv",
    "linguameta/LICENSE": f"{LINGUAMETA}/LICENSE",
    "cldr-49.1/territories.json": f"{CLDR}/cldr-json/cldr-localenames-full/main/en/territories.json",
    "cldr-49.1/languages-vi.json": f"{CLDR}/cldr-json/cldr-localenames-full/main/vi/languages.json",
    "cldr-49.1/languages-zh.json": f"{CLDR}/cldr-json/cldr-localenames-full/main/zh/languages.json",
    "cldr-49.1/territoryInfo.json": f"{CLDR}/cldr-json/cldr-core/supplemental/territoryInfo.json",
    "cldr-49.1/LICENSE": f"{CLDR}/LICENSE",
    # This table changes each day, and it has no version.
    "wikipedia/data.tab.json": "https://commons.wikimedia.org/wiki/Data:Wikipedia_statistics/data.tab?action=raw",
}
SHA256 = {
    "glottolog-5.4/languages.csv": "ecadbfd440f3d0c28182f676b7e49c6e38fd3d40774c7ae3d90bf28ca137fe90",
    "glottolog-5.4/values.csv": "f7f39813ed2ff80f71172a1f962b7ac19fb5306ac8aea55af168ad1219e330d7",
    "glottolog-5.4/LICENSE": "945fbcb37deca05bccd7c3ca0e261679f1f5373515504fdbad68f6f3cf6f49b9",
    "linguameta/linguameta.tsv": "dfd9e3c05be012ecdb42852fa9fd198649a8f61e4dde3927c3d78c770c57ad07",
    "linguameta/LICENSE": "a62fad56ef1233ed92f68ff2f2a38a3633de22a53e68438f0524044680ed2596",
    "cldr-49.1/territories.json": "1326fb3bcdf8b8cf63df73ea02ea7f8bf7a8362cbb60bd12bcdb53f3ad22bf04",
    "cldr-49.1/languages-vi.json": "7ae2140f647769aa48ca7642c9855fb34cb7ec38b6c5b24e9f4c9bde07e9d8dd",
    "cldr-49.1/languages-zh.json": "d48013fa97860489f72d7ed1fc870d6c27aa3de87581694ce2991ff0271cbf7e",
    "cldr-49.1/territoryInfo.json": "c8aa7654c87de234118f14ada0e1466eb09467bed4048da7eab3e7e63ffe335d",
    "cldr-49.1/LICENSE": "220ba0e1c43b99530d2d5bdb892a99dca0989414f51ab695ecd90163eaa1ec3b",
}

# The six steps of Glottolog in neutral words.
STATUS = {"1": "in full use", "2": "under pressure", "3": "few children learn it", "4": "mostly older speakers",
          "5": "a few older speakers", "6": "no first speakers now", "": "not rated"}
DESCRIBED = {"0": "long grammar", "1": "grammar", "2": "sketch", "3": "text or dictionary", "4": "word list or less",
             "": "not rated"}
WAVES = {0: "Wave 0", 1: "Wave 1", 2: "Wave 2", 3: "Wave 3", 4: "Wave 4, proposed", "P": "Partner lane",
         6: "Wave 6, profile only"}
FILES = [       # file, title, area, the families that go into it (None: all others)
    ("all-africa-atlantic-congo", "Africa 1: the Atlantic-Congo family", "Africa", {"Atlantic-Congo"}),
    ("all-africa-other-families", "Africa 2: all other families", "Africa", None),
    ("all-eurasia-indo-european", "Eurasia 1: the Indo-European family", "Eurasia", {"Indo-European"}),
    ("all-eurasia-other-families", "Eurasia 2: all other families", "Eurasia", None),
    ("all-papunesia-austronesian", "Papunesia 1: the Austronesian family", "Papunesia", {"Austronesian"}),
    ("all-papunesia-other-families", "Papunesia 2: all other families", "Papunesia", None),
    ("all-australia", "Australia", "Australia", None),
    ("all-north-america", "North America", "North America", None),
    ("all-south-america", "South America", "South America", None),
]
STEPS = {       # languages with a course: what it needs. The last step is all living languages
    3: "The first courses. They measure the hours, and this table gets real numbers",
    12: "One paid or steady reader for each language",
    40: "The step at 12 is done. More than one person who looks after readers",
    100: "Paid readers or partners for each language",
    300: "Partners who use the tools with no help from us",
    None: 'Not a plan. It shows why "taught" never becomes "listed"',
}


def short(n):
    if n < 1_000_000:
        return f"{n:,}"
    m = float(f"{n / 1e6:.3g}")
    return f"{m:,.0f} M" if m >= 100 or m == int(m) else f"{m:g} M"


def cell(text):
    return re.sub(r"\s+", " ", str(text)).replace("|", "\\|").replace("\u2013", "-").replace("\u2014", "-").strip()


def grid(head, rows):
    return "\n".join(["| " + " | ".join(head) + " |", "|" + " --- |" * len(head),
                      *("| " + " | ".join(map(cell, r)) + " |" for r in rows)])


def bold(row):
    return [f"**{x}**" for x in row]


def say_speakers(x):
    if not x["from"]:
        return ""
    a, b = x[x["from"]]
    text = short(a) if a else "CLDR " + short(b)
    if a and b and (a > 2 * b or b > 2 * a):
        text += "; CLDR " + short(b)
    return {"own": "", "part": "part: ", "group": "group: "}[x["from"]] + text + (" (check)" if x["high"] else "")


def say_wave(x):
    return f"{x['wave']}, partner" if x["partner"] else str(x["wave"])


def places(x, names):
    found = sorted((names.get(c, c) for c in x["countries"]), key=order)
    return ", ".join(found[:6]) + (f" and {len(found) - 6} more" if len(found) > 6 else "")


def area_file(title, rows, names, head, sign=False):
    """The text of one file with tables, and its languages: living, with no first speakers now, and other entries."""
    counted = [x for x in rows if x["kind"] in (SPOKEN, SIGNED)]
    living = [x for x in counted if x["status"] != SILENT]
    silent = [x for x in counted if x["status"] == SILENT]
    other = [x for x in rows if x["kind"] not in (SPOKEN, SIGNED)]

    def key(x):
        group = x["second"] if sign else x["family"]
        return AREAS.index(x["area"]) if sign else 0, x["family"] == "(isolate)", order(group), order(x["name"])

    def start(x):
        return [f"{x['area']}: {x['second']}" if sign else x["family"], x["name"], x["id"], x["iso"], places(x, names)]

    first = ["Area and group" if sign else "Family", "Name", "Glottocode", "ISO 639-3", "Countries"]
    facts = f"**{len(living):,} living languages** and {len(silent):,} with no first speakers now"
    if not sign:
        families = len({x["family"] for x in counted if x["family"] != "(isolate)"})
        alone = sum(x["family"] == "(isolate)" for x in counted)
        facts += f", in {families} famil{'y' if families == 1 else 'ies'}" + (f" and {alone} isolates" if alone else "")
    more = [] if sign else ["Speakers", "Script"]
    lines = [f"# {title}", "", head, "", facts + ".", "", "## Living languages", "", grid(
        [*first, "Status", "Description", *more, "Wave"],
        [[*start(x), STATUS[x["status"]], DESCRIBED[x["described"]],
          *([] if sign else [say_speakers(x), x["script"]]), say_wave(x)] for x in sorted(living, key=key)])]
    if silent:
        lines += ["", "## No first speakers now", "",
                  "Glottolog calls these languages extinct. The source puts two things into one class: languages that "
                  "nobody uses, and languages that people learn again today. So this list never says that a community "
                  "has no language. Ask before a page says more.", "", grid(
                      [*first, "Description", "Wave"],
                      [[*start(x), DESCRIBED[x["described"]], say_wave(x)] for x in sorted(silent, key=key)])]
    if other:
        lines += ["", "## Other entries of Glottolog", "",
                  "These are not in the count of languages above. The kind is the class of Glottolog, not a judgement "
                  "of ours.", "", grid(
                      ["Kind", *first[1:], "Status", "Description", "Wave"],
                      [[x["kind"], *start(x)[1:], STATUS[x["status"]], DESCRIBED[x["described"]], say_wave(x)]
                       for x in sorted(other, key=lambda x: (x["kind"], order(x["name"])))])]
    return "\n".join(lines) + "\n", living, silent, other


def cross(items, field, labels, first):
    """How many languages have each value, in each area."""
    def area(x):
        return "Sign" if x["kind"] == SIGNED else x["area"]

    columns = [*AREAS, "Sign"]
    count = Counter((field(x), area(x)) for x in items)
    rows = [(label, [count[key, c] for c in columns]) for key, label in labels.items()]
    total = [sum(area(x) == c for x in items) for c in columns]
    if sum(sum(n) for _, n in rows) != len(items):
        raise ValueError(f"the table with the column `{first}` does not have all languages")
    return grid([first, *columns, "All"],
                [[label, *(f"{n:,}" for n in (*found, sum(found)))] for label, found in rows if sum(found)]
                + [bold(["All", *(f"{n:,}" for n in (*total, len(items)))])])


def write_tables(langs, names, head, out):
    """Write the files with the tables. Each language is in one of them."""
    files = []
    for file, title, area, families in [*FILES, ("all-sign", "Sign languages of the world", None, None)]:
        special = {f for _, _, a, fs in FILES if a == area and fs for f in fs}
        rows = [x for x in langs.values() if (x["kind"] == SIGNED) == (area is None) and (area is None or (
            x["area"] == area and (x["family"] in families if families else x["family"] not in special)))]
        text, *found = area_file(title, rows, names, head, sign=area is None)
        (out / f"{file}.md").write_text(text, encoding="utf-8")
        files.append((file, *found))
    if sum(len(part) for _, *parts in files for part in parts) != len(langs):
        raise ValueError("a language is in no file, or in two")
    return files


def hours(plan, courses):
    low, high = plan["rule"]["hours"]
    return f"{courses * low:,} to {courses * high:,}"


def names_in(data, code, languages, rows):
    """How many languages have a name in Vietnamese or in Chinese in CLDR."""
    short_code = {r["iso_639_3_code"]: r["bcp_47_code"] for r in rows}
    found = read_json(data / f"cldr-49.1/languages-{code}.json")["main"][code]["localeDisplayNames"]["languages"]
    return sum(bool(x["iso"]) and (x["iso"] in found or short_code.get(x["iso"]) in found) for x in languages)


def facts(data, langs, plan, found, files, rows, lost, moved):
    """The numbers and the lists for the places `{{name}}` of the text."""
    counted = [x for x in langs.values() if x["kind"] in (SPOKEN, SIGNED)]
    other = [x for x in langs.values() if x["kind"] not in (SPOKEN, SIGNED)]
    living = [x for x in counted if x["status"] != SILENT]
    spoken = [x for x in living if x["kind"] == SPOKEN]
    placed = {k: [x for x in found["wave4"] if x["reason"] == k] for k in ("named", "text", "size")}
    moved = [x for x in moved if x["kind"] != SIGNED]

    def listing(items, key=lambda x: order(x["name"])):
        return ", ".join(f"{cell(x['name'])} `{x['iso'] or x['id']}`" for x in sorted(items, key=key))

    def number(items):
        return f"{sum(1 for _ in items):,}"

    f = {
        "files": grid(["File", "Living", "No first speakers now", "Other entries"], [
            *([f"[{file}.md]({file}.md)", *(f"{len(part):,}" for part in parts)] for file, *parts in files),
            bold(["Sum", f"{len(living):,}", f"{len(counted) - len(living):,}", f"{len(other):,}"])]),
        "status": cross(counted, lambda x: x["status"], STATUS, "Status"),
        "described": cross(living, lambda x: x["described"], DESCRIBED, "Living languages, best description"),
        "waves": cross(counted, lambda x: x["wave"], WAVES, "Wave"),
        "n_all": number(counted), "n_living": number(living), "n_other": len(other),
        "n_spoken": number(x for x in counted if x["kind"] == SPOKEN),
        "n_sign": number(x for x in counted if x["kind"] == SIGNED),
        "other_kinds": ", ".join(f"{n} {k.lower()}" for k, n in Counter(x["kind"] for x in other).most_common()),
        "other_waves": " and ".join(f"{x['name']} (wave {x['wave']})" for x in sorted(
            (x for x in other if x["wave"] in range(5)), key=lambda x: (x["wave"], x["name"]))) or "nothing",
        "n_grammar": number(x for x in living if x["described"] in GRAMMARS),
        "n_grammar_all": number(x for x in counted if x["described"] in GRAMMARS),
        "n_thin": number(x for x in living if x["described"] == "4"),
        "n_number": number(x for x in spoken if x["from"] == "own"),
        "n_group": number(x for x in spoken if x["from"] in ("part", "group")),
        "n_no_number": number(x for x in spoken if not x["from"]),
        "n_conflict": number(x for x in living if "; CLDR" in say_speakers(x)),
        "n_high": number(x for x in living if x["high"]),
        "list_high": ", ".join(f"{x['name']} {short(x['size'])}" for x in living if x["high"]),
        "n_no_iso": number(x for x in counted if not x["iso"]), "n_lost": lost,
        "n_moved": len(moved), "list_moved": ", ".join(sorted(x["name"] for x in moved)),
        "n_wave4": len(found["wave4"]), "n_next": len(found["next"]), "n_pool": len(found["pool"]),
        "n_doubles": len(found["doubles"]), "last_size": short(min((x["size"] for x in placed["size"]), default=0)),
        **{f"n_{k}": len(v) for k, v in placed.items()}, **{f"list_{k}": listing(v) for k, v in placed.items()},
        "list_next": listing(found["next"], lambda x: -x["size"]),
        "list_doubles": listing(found["doubles"], lambda x: -x["size"]),
        "places": plan["rule"]["places"], "articles": f"{plan['rule']['articles']:,}",
        "speakers": f"{plan['rule']['speakers']:,}",
        "lane": grid(["Why", "Languages"], [
            *([why, f"{n:,}"] for why, n in found["lane"].most_common()),
            bold(["Sum", f"{sum(found['lane'].values()):,}"])]),
        "hours": hours(plan, 1), "hours_wave4": hours(plan, len(found["wave4"])),
        "steps": grid(["Languages with a tested starter course", "People hours in sum", "What it needs"], [
            [f"{n or len(living):,}", hours(plan, n or len(living)), text] for n, text in STEPS.items()]),
        "pace": grid(["People hours in a week, all people together", "Starter courses in a year of 46 weeks"], [
            [f"{n:,}", " to ".join(dict.fromkeys(f"{n * 46 / h:.0f}" for h in reversed(plan["rule"]["hours"])))]
            for n in (10, 40, 200, 1000)]),
        **{f"n_names_{code}": names_in(data, code, counted, rows) for code in ("vi", "zh")},
        "checks": grid(["File", "SHA-256, first 16 signs"], [
            [f"`{name}`", f"`{hashlib.sha256((data / name).read_bytes()).hexdigest()[:16]}`"]
            for name in SOURCES if not name.endswith("LICENSE")]),
    }
    # The text is as "Wikipedia statistics: Wed Dec 30 01:02:03 2026".
    day = read_json(data / "wikipedia/data.tab.json")["description"]["en"].split(": ", 1)[1].split()
    f["wikipedia_day"] = f"{day[2]} {day[1]} {day[5]}"
    return f


def fill(text, values):
    if unknown := {m for m in re.findall(r"\{\{(\w+)\}\}", text) if m not in values}:
        raise ValueError(f"the text has places with no number: {', '.join(sorted(unknown))}")
    return re.sub(r"\{\{(\w+)\}\}", lambda m: str(values[m[1]]), text)


def download(url, wanted):
    with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=120) as r:
        content, length = r.read(LARGEST + 1), r.headers.get("Content-Length")
    if len(content) > LARGEST:
        raise ValueError(f"{url} has more than {LARGEST} bytes")
    # A connection that ends too early gives a short file and no error.
    if length and len(content) != int(length):
        raise ValueError(f"{url} gave {len(content)} of {length} bytes: run the command again")
    if wanted and hashlib.sha256(content).hexdigest() != wanted:
        raise ValueError(f"{url} is not the file that we know: its SHA-256 is different")
    return content


def fetch(data):
    """Download what is not in the folder. A file has its name only when it is complete."""
    for name, url in SOURCES.items():
        path = data / name
        if path.exists():
            print(f"{name}: is there")
            continue
        content = download(url, SHA256.get(name))
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_name(path.name + ".part")
        part.write_bytes(content)
        part.replace(path)
        print(f"{name}: {len(content):,} bytes")


def make(data, out, plan, text):
    glottolog, langs, moved = load(data)
    rows, lost = add_speakers(data, glottolog, langs)
    found = add_waves(langs, plan)
    for x in langs.values():
        # The number of a group is only right for the language that stands for the group.
        if x["from"] == "group" and x["wave"] not in range(5):
            x["from"], x["high"] = "", False
    names = read_json(data / "cldr-49.1/territories.json")["main"]["en"]["localeDisplayNames"]["territories"]
    names = {k: names.get(k + "-alt-short", v) for k, v in names.items() if "-alt-" not in k}
    head = (HERE / "tables.tpl.md").read_text(encoding="utf-8").strip()
    out.mkdir(parents=True, exist_ok=True)
    files = write_tables(langs, names, head, out)
    values = facts(data, langs, plan, found, files, rows, lost, moved)
    (out / "catalogue.md").write_text(fill(text.read_text(encoding="utf-8"), values), encoding="utf-8")
    print(f"{out}: {values['n_all']} languages, {values['n_living']} of them living, in {len(files)} files")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="command", required=True)
    f = sub.add_parser("fetch", help="download the sources, about 27 MB")
    m = sub.add_parser("make", help="write the tables and catalogue.md")
    for p in (f, m):
        p.add_argument("data", type=pathlib.Path, help="the folder with the sources")
    m.add_argument("out", type=pathlib.Path, help="the folder for all-*.md and catalogue.md")
    m.add_argument("--plan", type=pathlib.Path, default=HERE / "waves.toml", help="(waves.toml beside this file)")
    m.add_argument("--text", type=pathlib.Path, default=HERE / "catalogue.tpl.md",
                   help="the page with places for the numbers (catalogue.tpl.md beside this file)")
    a = ap.parse_args(argv)
    try:
        fetch(a.data) if a.command == "fetch" else make(a.data, a.out, read_plan(a.plan), a.text)
    except (OSError, ValueError) as e:
        print(f"catalogue: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
