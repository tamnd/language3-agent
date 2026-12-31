"""tools/catalogue: small sources with one language for each case of the rule."""

import csv
import hashlib
import io
import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "tools/catalogue"))

import catalogue  # noqa: E402
import languages  # noqa: E402

PLAN = """
[waves.0]
"First" = "aaa"
[waves.1]
[named]
"Small" = "bbb"
[partner_lane]
"Group" = ["ccc"]
[lists]
with_partner = []
left_out = ["zzz"]
community_owned = []
separate = []
[same_as]
[stands_for]
[rule]
places = 2
articles = 1000
speakers = 1000000
hours = [135, 165]
"""

# code, name, area, status, description, kind, speakers, articles
ROWS = [
    ("aaa", "First", "Eurasia", "1", "0", "Spoken_L1_Language", 5_000_000, 0),
    ("bbb", "Small", "Eurasia", "3", "4", "Spoken_L1_Language", 100, 0),
    ("ccc", "Partner", "Eurasia", "1", "0", "Spoken_L1_Language", 9_000_000, 0),
    ("ddd", "Large", "Africa", "1", "1", "Spoken_L1_Language", 3_000_000, 0),
    ("eee", "Next|one", "Africa", "1", "1", "Spoken_L1_Language", 2_000_000, 0),
    ("fff", "Wrong number", "Africa", "1", "1", "Spoken_L1_Language", 99_000_000, 0),
    ("ggg", "Island", "Australia", "1", "0", "Spoken_L1_Language", 4_000_000, 0),
    ("hhh", "Old", "Eurasia", "6", "0", "Spoken_L1_Language", 0, 0),
    ("iii", "Signs", "Eurasia", "1", "0", "Sign_Language", 0, 0),
    ("jjj", "No grammar", "Papunesia", "1", "3", "Spoken_L1_Language", 3_000_000, 0),
    ("zzz", "From a book", "Eurasia", "", "", "Artificial_Language", 0, 0),
]


def write_table(path, rows, delimiter=","):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        out = csv.DictWriter(f, rows[0], delimiter=delimiter)
        out.writeheader()
        out.writerows(rows)


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


@pytest.fixture
def data(tmp_path):
    folder = tmp_path / "data"
    listed, values, meta = [], [], []
    for iso, name, area, status, described, kind, speakers, _ in ROWS:
        listed.append({"ID": f"{iso}1234", "Name": name, "ISO639P3code": iso, "Level": "language", "Macroarea": area,
                       "Countries": "XX", "Language_ID": ""})
        for key, value in (("aes", status), ("med", described), ("category", kind), ("classification", "")):
            values.append({"Language_ID": f"{iso}1234", "Parameter_ID": key, "Value": value})
        meta.append({"bcp_47_code": iso, "iso_639_3_code": iso, "glottocode": f"{iso}1234",
                     "estimated_number_of_speakers": speakers or "", "writing_systems": "Latn",
                     "is_macrolanguage": "False", "macrolanguage_bcp_47_code": ""})
    write_table(folder / "glottolog-5.4/languages.csv", listed)
    write_table(folder / "glottolog-5.4/values.csv", values)
    write_table(folder / "linguameta/linguameta.tsv", meta, "\t")
    write_json(folder / "cldr-49.1/territoryInfo.json", {"supplemental": {"territoryInfo": {"XX": {
        "_population": "50000000", "languagePopulation": {"ddd": {"_populationPercent": "20"}}}}}})
    write_json(folder / "cldr-49.1/territories.json", {"main": {"en": {"localeDisplayNames": {"territories": {
        "XX": "The Long Name", "XX-alt-short": "Land"}}}}})
    for code in ("vi", "zh"):
        write_json(folder / f"cldr-49.1/languages-{code}.json", {"main": {code: {"localeDisplayNames": {"languages": {
            "aaa": "A"}}}}})
    write_json(folder / "wikipedia/data.tab.json", {
        "description": {"en": "Statistics. Last update: Wed Dec 30 13:45:17 UTC 2026"},
        "data": [[f"{iso}.wikipedia", 0, 0, articles] for iso, *_, articles in ROWS] + [["total.wikipedia", 0, 0, 9]]})
    (tmp_path / "waves.toml").write_text(PLAN, encoding="utf-8")
    return folder


def test_the_tables_and_the_page(data, tmp_path, capsys):
    out = tmp_path / "out"
    assert catalogue.main(["make", str(data), str(out), "--plan", str(tmp_path / "waves.toml")]) == 0
    assert "10 languages, 9 of them living, in 10 files" in capsys.readouterr().out
    africa = (out / "all-africa-other-families.md").read_text(encoding="utf-8")
    assert "| Next\\|one | eee1234 | eee | Land | in full use | grammar | 2 M | Latn | 6 |" in africa
    assert "| Large | ddd1234 | ddd | Land | in full use | grammar | 3 M; CLDR 10 M | Latn | 4 |" in africa
    assert "99 M (check) | Latn | 6 |" in africa
    page = (out / "catalogue.md").read_text(encoding="utf-8")
    assert "{{" not in page and "30 Dec 2026" in page
    assert "**By size, 1:** Large `ddd`." in page and "Next\\|one `eee`" in page


def test_the_wave_of_each_language(data, tmp_path):
    rows, langs, _ = languages.load(data)
    languages.add_speakers(data, rows, langs)
    found = languages.add_waves(langs, languages.read_plan(tmp_path / "waves.toml"))
    assert {x["iso"]: x["wave"] for x in langs.values()} == {
        "aaa": 0, "bbb": 4, "ccc": "P", "ddd": 4, "eee": 6, "fff": 6, "ggg": "P", "hhh": 6, "iii": "P", "jjj": 6,
        "zzz": "none"}
    assert [x["iso"] for x in found["high"]] == ["fff"] and [x["iso"] for x in found["next"]] == ["eee"]


def test_a_code_that_glottolog_does_not_have_stops_the_program(data, tmp_path, capsys):
    plan = tmp_path / "waves.toml"
    plan.write_text(PLAN.replace('"aaa"', '"qqq"'), encoding="utf-8")
    assert catalogue.main(["make", str(data), str(tmp_path / "out"), "--plan", str(plan)]) == 1
    assert "no language with the code qqq" in capsys.readouterr().err


def test_a_place_with_no_number_is_a_fault():
    assert catalogue.fill("{{a}} and {{a}}", {"a": 3}) == "3 and 3"
    with pytest.raises(ValueError, match="b, c"):
        catalogue.fill("{{c}} {{b}} {{a}}", {"a": 3})


def test_the_plan_of_this_repository_has_each_language_one_time():
    plan = languages.read_plan(ROOT / "tools/catalogue/waves.toml")
    codes = [c for part in (*plan["waves"].values(), plan["named"], plan["partner_lane"])
             for found in part.values() for c in found]
    assert len(codes) == len(set(codes)) > 100


class Answer(io.BytesIO):
    def __init__(self, content, length):
        super().__init__(content)
        self.headers = {"Content-Length": str(length)}


def test_fetch_takes_only_what_is_complete_and_known(tmp_path, monkeypatch, capsys):
    good = hashlib.sha256(b"good").hexdigest()
    monkeypatch.setattr(catalogue, "SOURCES", {"a/one": "https://example.org/1", "a/two": "https://example.org/2"})
    monkeypatch.setattr(catalogue, "SHA256", {"a/two": good})
    answers = []
    monkeypatch.setattr(catalogue.urllib.request, "urlopen", lambda *a, **k: Answer(*answers.pop(0)))
    for answers[:], message in (([(b"good", 4), (b"go", 4)], "gave 2 of 4 bytes"), ([(b"evil", 4)], "is not the file")):
        assert catalogue.main(["fetch", str(tmp_path)]) == 1
        assert message in capsys.readouterr().err
        assert [p.name for p in (tmp_path / "a").iterdir()] == ["one"]
    answers[:] = [(b"good", 4)]
    assert catalogue.main(["fetch", str(tmp_path)]) == 0
    assert (tmp_path / "a/two").read_bytes() == b"good"


@pytest.mark.parametrize(("number", "text"), [(999_999, "999,999"), (1_234_567, "1.23 M"), (82_000_000, "82 M"),
                                              (1_190_000_000, "1,190 M")])
def test_a_large_number_is_a_size(number, text):
    assert catalogue.short(number) == text
