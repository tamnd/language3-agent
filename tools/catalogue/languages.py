"""The languages of the world from open sources, with their speakers, and the wave of each one.

Glottolog says which languages there are. LinguaMeta and Unicode CLDR say how many people speak them, and Wikipedia how
much open text there is. waves.toml says what a person decided, and the rule for the rest.
"""

import csv
import json
import tomllib
import unicodedata
from collections import Counter, defaultdict

AREAS = ("Africa", "Eurasia", "Papunesia", "Australia", "North America", "South America")
NEW_WORLD = {"Australia", "North America", "South America"}
SPOKEN, SIGNED = "Spoken L1 Language", "Sign Language"
SILENT = "6"                    # the status of Glottolog for "no first speakers now"
GRAMMARS = ("0", "1")           # the best description is a long grammar or a grammar
# Wikipedia uses some codes that are not BCP 47.
WIKIPEDIA = {
    "als": "gsw", "bat-smg": "sgs", "fiu-vro": "vro", "zh-min-nan": "nan", "zh-yue": "yue", "nds-nl": "nds", "no": "nb",
    "bh": "bho", "be-tarask": "be", "roa-rup": "rup", "map-bms": "jv", "cbk-zam": "cbk", "simple": "en", "zh": "cmn"}


def table(path, delimiter=","):
    csv.field_size_limit(10**9)
    with open(path, encoding="utf-8", newline="") as f:
        yield from csv.DictReader(f, delimiter=delimiter)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def order(name):
    """The key to sort names: without marks, and without the signs for clicks at the start."""
    plain = unicodedata.normalize("NFD", name)
    return "".join(c for c in plain if not unicodedata.combining(c)).lower().lstrip("'!|=ǀǁǂǃ "), name


def load(data):
    """(all rows of Glottolog, {glottocode: language}, the languages with more than one area)"""
    glottolog = {r["ID"]: r for r in table(data / "glottolog-5.4/languages.csv")}
    values = defaultdict(dict)
    for r in table(data / "glottolog-5.4/values.csv"):
        if r["Parameter_ID"] in ("aes", "med", "category", "classification"):
            values[r["Language_ID"]][r["Parameter_ID"]] = r["Value"]
    langs = {}
    for code, r in glottolog.items():
        v = values[code]
        if r["Level"] != "language" or v.get("category") == "Bookkeeping":
            continue
        path = [x for x in v.get("classification", "").split("/") if x]
        langs[code] = {
            "id": code, "name": r["Name"], "iso": r["ISO639P3code"], "kind": v.get("category", "").replace("_", " "),
            "areas": [a for a in r["Macroarea"].split(";") if a],
            "countries": [c for c in r["Countries"].split(";") if c],
            "status": v.get("aes", ""), "described": v.get("med", ""), "top": path[0] if path else "",
            "family": glottolog[path[0]]["Name"] if path else "(isolate)",
            "second": glottolog[path[1]]["Name"] if len(path) > 1 else "(alone)",
            # The numbers of speakers as (LinguaMeta, CLDR): of the language, of its largest variety, of its group.
            "own": None, "part": None, "group": None,
            "script": "", "macro": "", "official": False, "articles": 0, "group_articles": 0}
    # One area for each language: the one where most languages of its family are.
    count = defaultdict(Counter)
    for x in langs.values():
        if len(x["areas"]) == 1 and x["top"]:
            count[x["top"]][x["areas"][0]] += 1
    moved = [x for x in langs.values() if len(x["areas"]) != 1]
    for x in langs.values():
        best = [a for a, _ in count[x["top"]].most_common() if a in x["areas"] or not x["areas"]]
        x["area"] = best[0] if len(x["areas"]) != 1 and best else (x["areas"] or ["Eurasia"])[0]
    return glottolog, langs, moved


def cldr_speakers(countries):
    """{code: speakers in all countries}, and the codes with an official status somewhere."""
    speakers, official = Counter(), set()
    for country in countries.values():
        for code, x in country.get("languagePopulation", {}).items():
            code = code.split("_")[0]
            speakers[code] += int(country["_population"]) * float(x.get("_populationPercent", 0)) / 100
            if x.get("_officialStatus") in ("official", "de_facto_official", "official_regional"):
                official.add(code)
    return speakers, official


def wikipedia_articles(rows):
    out = Counter()
    for site, _, _, articles, *_ in rows:
        if site.endswith(".wikipedia") and not site.startswith("total"):
            code = site.removesuffix(".wikipedia")
            code = WIKIPEDIA.get(code, code)
            out[code] = max(out[code], int(articles))
    return out


def add_speakers(data, glottolog, langs):
    """Write speakers, scripts and articles into the languages. It gives the rows that LinguaMeta has, and how many
    of them have no place in Glottolog."""
    countries = read_json(data / "cldr-49.1/territoryInfo.json")["supplemental"]["territoryInfo"]
    people = {c: int(x["_population"]) for c, x in countries.items()}
    cldr, official = cldr_speakers(countries)
    articles = wikipedia_articles(read_json(data / "wikipedia/data.tab.json")["data"])
    rows = list(table(data / "linguameta/linguameta.tsv", "\t"))
    by_iso = {r["ISO639P3code"]: code for code, r in glottolog.items() if r["ISO639P3code"]}

    def both(row):
        return int(row["estimated_number_of_speakers"] or 0), round(cldr[row["bcp_47_code"]])

    macro = {r["bcp_47_code"]: r for r in rows if r["is_macrolanguage"] == "True"}
    lost = 0
    for r in rows:
        code = r["bcp_47_code"]
        found = r["glottocode"] if r["glottocode"] in glottolog else by_iso.get(r["iso_639_3_code"], "")
        level = glottolog[found]["Level"] if found else ""
        if level == "language" and found in langs:
            x = langs[found]
            x["own"] = both(r) if any(both(r)) else None
            x["script"], x["macro"] = r["writing_systems"], r["macrolanguage_bcp_47_code"]
            x["official"] = code in official
        elif level == "dialect" and glottolog[found]["Language_ID"] in langs:
            x = langs[glottolog[found]["Language_ID"]]
            if both(r)[0] > (x["part"] or (0,))[0]:
                x["part"] = both(r)
            x["script"] = x["script"] or r["writing_systems"]
        else:
            lost += code not in macro
            continue
        x["articles"] = max(x["articles"], articles[code])
    for x in langs.values():
        if x["macro"] in macro:
            x["group"], x["group_articles"] = both(macro[x["macro"]]), articles[x["macro"]]
        x["articles"] = max(x["articles"], articles[x["iso"]])
        room = sum(people.get(c, 0) for c in x["countries"])
        x["size"], x["from"], x["high"] = 0, "", False
        for key in ("own", "part", "group"):
            if x[key] and max(x[key]):
                x["size"], x["from"] = x[key][0] or x[key][1], key
                x["high"] = 0 < room < x["size"]        # more speakers than people in its countries
                break
    return rows, lost


def read_plan(path):
    """waves.toml, with a list of codes for each name."""
    plan = tomllib.loads(path.read_text(encoding="utf-8"))
    for part in (*plan["waves"].values(), plan["named"], plan["partner_lane"]):
        for name, codes in part.items():
            part[name] = [codes] if isinstance(codes, str) else codes
    return plan


def add_waves(langs, plan):
    """Write the wave into each language. It gives the lists behind wave 4, and how many are in the partner lane."""
    rule, lists = plan["rule"], {k: set(v) for k, v in plan["lists"].items()}
    by_iso = {x["iso"]: x for x in langs.values() if x["iso"]}

    def ids(part):
        codes = [c for found in part.values() for c in found]
        if unknown := [c for c in codes if c not in by_iso]:
            raise ValueError(f"Glottolog has no language with the code {', '.join(unknown)}")
        return {by_iso[c]["id"] for c in codes}

    for x in langs.values():
        x["wave"], x["partner"] = None, x["iso"] in lists["with_partner"]
    for wave, part in plan["waves"].items():
        for code in ids(part):
            langs[code]["wave"] = int(wave)
    partner, named = ids(plan["partner_lane"]), ids(plan["named"])
    home = {}       # the area where most languages of a family are
    for (top, area), _ in Counter((x["top"], x["area"]) for x in langs.values()).most_common():
        home.setdefault(top, area)

    def native(x):
        """A language of a people of the Americas or of Australia, and not one that came there later."""
        return x["area"] in NEW_WORLD and (not x["top"] or home[x["top"]] in NEW_WORLD)

    pool, high = [], []
    for x in langs.values():
        if x["kind"] != SPOKEN or x["status"] == SILENT or x["wave"] is not None:
            continue
        if x["id"] in named:
            pool.append(x)
            continue
        if x["described"] not in GRAMMARS or x["status"] not in ("1", "2") or x["id"] in partner or native(x):
            continue
        large = x["from"] == "own" and x["size"] >= rule["speakers"]
        if large and x["high"]:
            high.append(x)
        elif large or x["status"] == "1" and x["official"] and x["articles"] >= rule["articles"]:
            pool.append(x)
    # A near double is a member of a macrolanguage that is there already, with no Wikipedia of its own.
    taken = {x["macro"] for x in langs.values() if x["wave"] is not None and x["macro"]} - lists["separate"]
    best = {}
    for x in sorted(pool, reverse=True, key=lambda x: (
            x["iso"] == plan["stands_for"].get(x["macro"]), x["id"] in named, x["articles"], x["size"])):
        if x["macro"]:
            best.setdefault(x["macro"], x["id"])

    def double(x):
        macro = x["macro"]
        return x["iso"] in plan["same_as"] or (
            macro and macro not in lists["separate"] and x["id"] not in named and x["articles"] < rule["articles"]
            and (macro in taken or best[macro] != x["id"]))

    def has_text(x):
        return x["articles"] >= rule["articles"] or (
            x["group_articles"] >= rule["articles"] and best.get(x["macro"]) == x["id"])

    # Equal sizes are common, because the source rounds: then the articles, the longer grammar, and the name decide.
    keep = sorted((x for x in pool if not double(x)), key=lambda x: (
        x["id"] not in named, not has_text(x), -x["size"], -x["articles"], x["described"], order(x["name"])))
    wave4 = keep[:rule["places"]]
    for x in wave4:
        x["wave"] = 4
        x["reason"] = "named" if x["id"] in named else "text" if has_text(x) else "size"
    lane = Counter()
    for x in langs.values():
        if x["wave"] is not None:
            continue
        x["wave"], why = 6, None
        if x["iso"] in lists["left_out"]:
            x["wave"] = "none"
        elif x["status"] == SILENT:
            pass
        elif x["kind"] == SIGNED:
            why = "sign language"
        elif x["id"] in partner:
            why = "named in the plan"
        elif x["id"] in lists["community_owned"] or (native(x) and x["kind"] == SPOKEN):
            why = "language of a people of the Americas or Australia"
        elif x["status"] in ("2", "3", "4", "5"):
            why = 'Glottolog status from "under pressure" to "a few older speakers"'
        if why:
            x["wave"] = "P"
            lane[why] += x["kind"] in (SPOKEN, SIGNED)
    return {"wave4": wave4, "next": keep[rule["places"]:], "doubles": [x for x in pool if double(x)], "high": high,
            "lane": lane, "pool": pool}
