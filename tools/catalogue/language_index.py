"""Write the tables of languages/README.md from the heads of the plan files.

usage: language_index.py FOLDER

It prints one table for each wave, and it names each plan without a checklist.
"""
import pathlib
import re
import sys

REGIONS = {
    "east-asia": "East Asia", "southeast-asia": "Southeast Asia", "south-asia": "South Asia",
    "central-asia": "Central Asia", "caucasus": "Caucasus", "middle-east-north-africa": "Middle East and North Africa",
    "west-central-africa": "West and Central Africa", "east-southern-africa": "East and Southern Africa",
    "europe": "Europe", "north-america": "North America and the Caribbean",
    "central-south-america": "Mexico, Central and South America", "pacific-australia": "Pacific and Australia",
    "ancient": "Ancient", "constructed": "Constructed", "creole": "Creoles", "sign": "Sign languages",
}
SKIP = ("region-", "all-", "catalogue", "README")


def head(path):
    """The head of one plan, and the number of its boxes."""
    text = path.read_text(encoding="utf-8")
    block = text.split("---", 2)[1]
    out = {}
    for line in block.splitlines():
        if ": " in line and not line.startswith(" "):
            key, value = line.split(": ", 1)
            value = re.sub(r"\s+#.*$", "", value).strip().strip('"')
            out[key] = value
    boxes = re.findall(r"^- \[[ x]\]", text, re.M)
    out["boxes"] = len(boxes)
    out["file"] = path.name
    return out


def main(folder):
    rows = [head(p) for p in sorted(pathlib.Path(folder).glob("*.md")) if not p.name.startswith(SKIP)]
    order = list(REGIONS)
    for wave in sorted({r["wave"] for r in rows}):
        part = [r for r in rows if r["wave"] == wave]
        print(f"\n## Wave {wave}: {len(part)} languages\n")
        print("| Region | Languages |\n| --- | --- |")
        for region in order:
            here = [r for r in part if r["region"] == region]
            if not here:
                continue
            cells = []
            for r in here:
                name = re.split(r"[,(]", r["name"])[0].strip() if not r["name"].startswith("Bosnian, ") else r["name"]
                mark = " (P)" if r["partner"] == "yes" else ""
                cells.append(f"[{name}]({r['file']}) {r['highest']}{mark}")
            print(f"| [{REGIONS[region]}](region-{region}.md) | {', '.join(cells)} |")
    print(len(rows), "files,", sum(1 for r in rows if r["partner"] == "yes"), "partner", file=sys.stderr)
    for r in rows:
        if r["boxes"] == 0:
            print("no checklist:", r["file"], file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv[1])
