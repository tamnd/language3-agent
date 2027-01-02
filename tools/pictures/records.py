#!/usr/bin/env python3
"""Write the pictures and one record for each: the people, the animals and the icons for words.

usage:
  python records.py people DRAWN OUT [--only vi,zh]
  python records.py icons OUT [--set FOLDER]

`people` takes the files of avatars.mjs in DRAWN and the drawings in animals/. It cuts each body to its drawing.
`icons` takes the icons of the words in icons.json from the installed package of Phosphor, and the icons that Phosphor
does not have from the folder icons/. Such an icon has the name of its set, as lucide/apple or own/olive.
A record NAME.yaml stands next to each NAME.svg: who made it, the licence, the changes, and a text for people who
do not see the picture, in English, Vietnamese and Chinese.
"""

import argparse
import datetime
import functools
import hashlib
import io
import json
import pathlib
import re
import subprocess
import sys

import yaml

HERE = pathlib.Path(__file__).parent
CC0 = {"licence": "CC0 1.0", "licence_url": "https://creativecommons.org/publicdomain/zero/1.0/"}
NOTIONISTS = {
    "author": "Zoish", "source": "https://heyzoish.gumroad.com/l/notionists", **CC0,
    "made_with": "DiceBear 9.4.3 (@dicebear/core and @dicebear/notionists), MIT",
    "made_with_url": "https://github.com/dicebear/dicebear",
}
OWN = {"author": "the makers of Language 3.0", "source": "drawn for Language 3.0", **CC0}
PHOSPHOR = {
    "author": "Phosphor Icons", "source": "https://github.com/phosphor-icons/core", "licence": "MIT",
    "licence_url": "https://github.com/phosphor-icons/core/blob/main/LICENSE",
    "made_with": "@phosphor-icons/core 2.1.1, regular",
}
LUCIDE = {
    "author": "Lucide Icons and Contributors", "source": "https://github.com/lucide-icons/lucide", "licence": "ISC",
    "licence_url": "https://github.com/lucide-icons/lucide/blob/main/LICENSE", "made_with": "lucide-static 1.97.0",
}
TABLER = {
    "author": "Paweł Kuna", "source": "https://github.com/tabler/tabler-icons", "licence": "MIT",
    "licence_url": "https://github.com/tabler/tabler-icons/blob/main/LICENSE",
    "made_with": "@tabler/icons 3.64.0, outline",
}
SETS = {"lucide": ("Lucide", LUCIDE), "tabler": ("Tabler", TABLER), "own": ("Drawing", OWN)}
FEELING = {
    "normal": {"en": "", "vi": "", "zh": ""},
    "happy": {"en": " The face is happy.", "vi": " Vẻ mặt vui.", "zh": "表情高兴。"},
    "surprised": {"en": " The face is surprised.", "vi": " Vẻ mặt ngạc nhiên.", "zh": "表情惊讶。"},
}
BOX = re.compile(r'viewBox="([^"]+)"')


@functools.cache
def data(name):
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def box(svg):
    return [float(n) for n in BOX.search(svg).group(1).split()]


def sized(svg):
    """The drawing with its own width and height, for programs that do not read the viewBox."""
    _, _, w, h = box(svg)
    return svg.replace("<svg ", f'<svg width="{w:.0f}" height="{h:.0f}" ', 1), int(w), int(h)


def crop(svg):
    """The drawing without the white space around it. A body goes to the lower edge of the paper and stays there."""
    from PIL import Image, ImageChops

    wide, edge = 600, 6
    command = ["rsvg-convert", "-w", str(wide), "-b", "white"]
    png = subprocess.run(command, input=svg.encode(), capture_output=True, check=True).stdout
    image = Image.open(io.BytesIO(png)).convert("L")
    left, top, right, bottom = ImageChops.invert(image).point(lambda v: 255 * (v > 40)).getbbox()
    left, top, right = max(0, left - edge), max(0, top - edge), min(image.width, right + edge)
    bottom = image.height if bottom >= image.height - 2 else min(image.height, bottom + edge)
    x, y, w, _ = box(svg)
    k = w / wide
    new = f"{x + left * k:.0f} {y + top * k:.0f} {(right - left) * k:.0f} {(bottom - top) * k:.0f}"
    return BOX.sub(f'viewBox="{new}"', svg, count=1)


OWN_PARTS = {
    "lines": "own lines of age", "cheeks": "own lines of age", "eye-lines": "own lines of age",
    "apron": "own drawing of an apron", "glasses-up": "own drawing of glasses on the hair",
    "headphones": "own drawing of headphones", "helmet": "own drawing of a bicycle helmet",
    "motor-helmet": "own drawing of a helmet", "mask": "own drawing of a mask", "towel": "own drawing of a towel",
    "pencil": "own drawing of a pencil", "pencil-ear": "own drawing of a pencil",
    "station-cap": "own drawing of a cap", "sun-hat": "own drawing of a hat",
    "stethoscope": "own drawing of a stethoscope", "bow-tie": "own drawing of a bow tie",
    "earrings": "own drawing of an earring", "badge": "own drawing of a badge", "oil": "own drawing of a stain",
    "necklace": "own drawing of a necklace", "headphones-neck": "own drawing of headphones",
    "cloth": "own drawing of a cloth", "popcorn": "own drawing of popcorn", "baby": "own drawing of a baby",
    "guitar": "own drawing of a guitar", "accordion": "own drawing of an accordion",
    "microphone": "own drawing of a microphone", "tape": "own drawing of a measuring tape",
    "strap": "own drawing of a strap", "spoon": "own drawing of a spoon", "scarf-striped": "own drawing of a scarf",
    "brooch": "own drawing of a brooch", "plait": "own drawing of a plait", "plait-light": "own drawing of a plait",
    "headband": "own drawing of a hair band", "strand": "own drawing of a white strand",
    "cord": "own drawing of a cord", "sunglasses-up": "own drawing of sunglasses on the hair",
    "hat-brim": "own drawing of a hat", "paper-cap": "own drawing of a paper cap",
    "stubble": "own drawing of a short beard",
    "freckles": "own drawing of freckles",
    "name-tag": "own drawing of a name tag", "tablet": "own drawing of a wax tablet",
    "waistcoat": "own drawing of a waistcoat", "big-key": "own drawing of a big key",
    "mane": "own drawing of long hair in the neck", "knit": "own drawing of the stitches of a jumper",
    "cape": "own drawing of a cape", "hand-heart": "own drawing of a hand on the heart",
    "plan": "own drawing of a rolled plan", "keys": "own drawing of a bunch of keys",
    "open-book": "own drawing of an open book", "cap-back": "own drawing of a cap turned back",
    "life-jacket": "own drawing of a life jacket", "notebooks": "own drawing of a pile of notebooks",
    "wheel": "own drawing of a steering wheel", "stamp": "own drawing of a stamp and a paper",
    "loaf": "own drawing of a filled loaf", "punch": "own drawing of a ticket punch and a ticket",
    "lens": "own drawing of a magnifying glass",
    "mug": "own drawing of a hot mug", "cards": "own drawing of a hand of playing cards",
    "clapper": "own drawing of a clapperboard", "reel": "own drawing of a reel of film",
    "buns": "own drawing of a basket of bread rolls",
    "overalls": "own drawing of work trousers with a bib", "goat": "own drawing of the head of a goat",
    "parcel": "own drawing of a parcel with string", "rose": "own drawing of a rose behind the ear",
    "banana": "own drawing of a banana", "newspaper": "own drawing of a newspaper",
    "tray": "own drawing of a covered tray", "rice-ball": "own drawing of a rice ball",
    "eggs": "own drawing of a basket of eggs", "krama": "own drawing of a checked scarf",
    "cowl": "own drawing of a cowl", "cross": "own drawing of a cross", "camel": "own drawing of a camel",
    "dog": "own drawing of a dog", "hen": "own drawing of a hen", "bowl": "own drawing of a bowl",
    "fish": "own drawing of a fish", "screwdriver": "own drawing of a screwdriver",
    "soap": "own drawing of a bar of soap", "photo": "own drawing of a photo",
    "brush": "own drawing of a paint brush", "brush-ear": "own drawing of a paint brush",
    "paint": "own drawing of paint spots", "plant": "own drawing of a plant", "phone": "own drawing of a phone",
    "card": "own drawing of a card", "drawing": "own drawing of a drawing in a pocket",
    "shirt-quiet": "own drawing of a printed shirt", "handbag": "own drawing of a handbag",
    "mirror": "own drawing of a dentist's mirror", "pot": "own drawing of a cooking pot",
    "corsage": "own drawing of a flower", "stylus": "own drawing of a stylus", "laptop": "own drawing of a laptop",
    "folder": "own drawing of a folder", "cupboard": "own drawing of a cupboard",
    "headdress": "own drawing of a head cloth", "long-beard": "own drawing of a long beard",
    "beret": "own drawing of a beret", "stick": "own drawing of a walking stick", "letter": "own drawing of a letter",
    "crown": "own drawing of a crown", "cabbage": "own drawing of a cabbage",
    "hard-hat": "own drawing of a safety helmet", "dust": "own drawing of dust", "mango": "own drawing of a mango",
    "clock": "own drawing of an alarm clock", "plaits": "own drawing of two plaits with bows",
    "boat": "own drawing of a small wooden boat", "stripes": "own drawing of stripes on the clothes",
    "camera": "own drawing of a camera on a strap",
    "wrench": "own drawing of a wrench", "coffee-cake": "own drawing of a pot of coffee and a piece of cake",
    "drum": "own drawing of a drum", "buttons": "own drawing of the buttons of a uniform",
    "veil": "own drawing of a veil", "rolls": "own drawing of book rolls", "book-box": "own drawing of a box",
    "lantern": "own drawing of a lantern", "oil-lamp": "own drawing of an oil lamp",
    "headset": "own drawing of a headset", "loupe": "own drawing of a small magnifying glass",
    "cap-small": "own drawing of a small cap", "neck-pillow": "own drawing of a neck pillow",
    "rope": "own drawing of a rope", "fruit-basket": "own drawing of a basket of fruit",
    "whistle": "own drawing of a whistle", "sheet": "own drawing of a sheet of paper",
    "cone-hat": "own drawing of a hat of leaves", "fan": "own drawing of a fan",
    "neck-scarf": "own drawing of a small scarf", "sari": "own drawing of a sari", "scar": "own drawing of a scar",
    "umbrella": "own drawing of an umbrella", "bag": "own drawing of a bag",
    "motorbike": "own drawing of a motorbike", "house-model": "own drawing of a model of a house",
    "notebook": "own drawing of a notebook", "chalk": "own drawing of a piece of chalk",
    "paper-bag": "own drawing of a paper bag", "paper-cone": "own drawing of a paper cone",
    "curve": "own drawing of a sheet with a curve", "note-cards": "own drawing of a few cards",
    "memoir": "own drawing of a book with a boat", "tickets": "own drawing of lottery tickets",
    "torch": "own drawing of a torch", "quill": "own drawing of a quill",
    "bridal-ring": "own drawing of the round head dress of a bride",
    "mob-cap": "own drawing of a cap with a frill",
    "printed-sheets": "own drawing of printed sheets",
    "purse": "own drawing of a purse",
    "jugs": "own drawing of two jugs",
    "lyre": "own drawing of a lyre",
    "ears-big": "own drawing of large ears",
    "leaf": "own drawing of a leaf",
    "scratch": "own drawing of a scratch",
    "ink": "own drawing of a spot of ink",
    "type-letter": "own drawing of a metal letter",
    "olive": "own drawing of an olive",
    "eye-lens": "own drawing of a lens before the eye",
    "hands-cheeks": "own drawing of hands on the cheeks",
    "cheese": "own drawing of a piece of cheese",
    "thick-book": "own drawing of a thick book",
    "big-book": "own drawing of a large book",
    "bundle": "own drawing of a bundle of letters",
    "film-strip": "own drawing of a strip of film",
    "fedora": "own drawing of a black hat",
    "glasses-chain": "own drawing of a chain for glasses",
    "straw-hat": "own drawing of a straw hat",
    "bands": "own drawing of the white bands of a lawyer",
    "typewriter": "own drawing of a typewriter",
    "register": "own drawing of an old register",
    "bucket": "own drawing of a wooden bucket",
    "watering-can": "own drawing of a watering can",
    "linen-cap": "own drawing of a linen cap",
    "paper-pile": "own drawing of a pile of paper",
    "seaweed": "own drawing of a bunch of seaweed",
    "file-piles": "own drawing of a high pile of files",
    "bowl-spoon": "own drawing of a bowl with a spoon",
    "hammer": "own drawing of a small hammer",
    "calculator": "own drawing of a pocket calculator",
    "finger-lips": "own drawing of a hand with one finger on the lips",
    "loupe-cord": "own drawing of a magnifying glass on a cord",
    "apron-flowers": "own drawing of an apron with flowers",
    "pan-tapioca": "own drawing of a pan with a folded tapioca", "watch": "own drawing of a wrist watch",
    "helmet-arm": "own drawing of a motorcycle helmet and four envelopes",
    "arms-folded": "own drawing of folded arms", "tweezers": "own drawing of tweezers in a pocket",
    "ticket-pocket": "own drawing of a train ticket in a pocket", "handkerchief": "own drawing of a handkerchief",
    "tape-measure": "own drawing of a tape measure", "hammer-pocket": "own drawing of a small hammer in a pocket",
    "baton": "own drawing of a hand with a small stick", "drops": "own drawing of drops of water",
    "tuning-fork": "own drawing of a tuning fork", "book-cloth": "own drawing of a book in a towel",
    "flat-cap": "own drawing of a flat cap",
    "receiver": "own drawing of a hand with the receiver of an old telephone", "shawl": "own drawing of a shawl",
    "hand-cheek": "own drawing of a hand on the cheek", "hand-spoon": "own drawing of a hand with a spoon",
    "chalk-sleeve": "own drawing of chalk on a sleeve", "tear": "own drawing of a tear",
    "beads": "own drawing of a string of beads", "hand-ear": "own drawing of a hand behind the ear",
    "folding-ruler": "own drawing of a folding ruler", "flower-bunch": "own drawing of a bunch of flowers",
}


def split(stem):
    """The kind, the person and the mood in the name of a file, as body-lan or face-lan-happy."""
    kind, name, *mood = stem.split("-")
    return kind, name, mood[0] if mood else "normal"


def chosen(person, kind, mood):
    """The names of the parts in one picture."""
    parts = {**person["parts"], **data("moods.json")[mood], **person.get("moods", {}).get(mood, {})}
    if kind == "face":
        parts.pop("gesture", None)
    return parts


def changes(person):
    """What is different from the set."""
    if "parts" not in person:
        return "None, a new drawing"
    parts, mine = person["parts"], person.get("own", [])
    found = [
        ("light" in person, "hair white with a black line"),
        ("darkHat" in person, "the cap in black"),
        ("lightBeard" in person, "beard white with a black line"),
        ("child" in person, "smaller body and a lower face for a child"),
        ("size" in person, "drawn in another size"),
        (f"hair-{parts['hair']}" in data("own.json"), "own drawing of the head"),
        (f"body-{parts['body']}" in data("own.json"), "own drawing of the clothes"),
        (f"eyes-{parts.get('eyes')}" in data("own.json"), "own drawing of the eyes"),
        *((True, text) for text in sorted({OWN_PARTS[name] for name in mine}, reverse=True)),
        ("glasses" in parts, "brows moved up"),
    ]
    return "; ".join(["Parts put together, cut to size", *(text for there, text in found if there)])


def describe(person, mood):
    name, look, feeling = person["name"], person["look"], FEELING[mood]
    return {
        "en": f"Line drawing of {name['en']}: {look['en']}.{feeling['en']}",
        "vi": f"Hình vẽ nét {name['vi']}: {look['vi']}.{feeling['vi']}",
        "zh": f"{name['zh']}（线条画）：{look['zh']}。{feeling['zh']}",
    }


def write(out, language, name, svg, day, *, title, alt, origin, change, role, **more):
    """Write one picture and its record."""
    svg, width, height = sized(svg)
    folder = pathlib.Path(out, language)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{name}.svg").write_text(svg, encoding="utf-8", newline="\n")
    record = {
        "id": f"{language}/{name}", "file": f"{name}.svg", "title": title, **origin, "changes": change,
        "width": width, "height": height, "focus": [0.5, 0.5], "alt": alt, "people": "no",
        "language": language, "role": role, **more,
        "sha256": hashlib.sha256(svg.encode()).hexdigest(), "retrieved": day,
    }
    text = yaml.safe_dump(record, allow_unicode=True, sort_keys=False, width=10**6)
    (folder / f"{name}.yaml").write_text(text, encoding="utf-8", newline="\n")


def people(drawn, out, only=(), day=None):
    cast, count = data("people.json"), 0
    for path in sorted([*pathlib.Path(drawn).glob("*/*.svg"), *(HERE / "animals").glob("*/*.svg")]):
        language = path.parent.name
        kind, name, mood = split(path.stem)
        if only and language not in only:
            continue
        person = cast[f"{language}/{name}"]
        svg = path.read_text(encoding="utf-8")
        set_ = "parts" in person
        more = {"options": chosen(person, kind, mood)} if set_ else {}
        write(out, language, path.stem, crop(svg) if kind == "body" else svg, day,
              title=f"{'Notionists' if set_ else 'Drawing'}: {person['name']['en']}", alt=describe(person, mood),
              origin=NOTIONISTS if set_ else OWN, change=changes(person), role=kind, mood=mood, **more)
        count += 1
    return count


def icon_alt(icon):
    words = data("icons.json")["icons"][icon]
    return {"en": f"Icon: {words['en']}.", "vi": f"Biểu tượng: {words['vi']}.", "zh": f"图标：{words['zh']}。"}


def fit(svg):
    """An icon of 24 units with a line of 2 in the size of Phosphor: 256 units, a line of 16 and an edge of 24."""
    paths = re.sub(r"\s*\n\s*", "", svg[svg.index(">", svg.index("<svg")) + 1:svg.rindex("</svg>")])
    paths = re.sub(r'<path stroke="none" d="M0 0h24v24H0z" fill="none" ?/>', "", paths)
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256" fill="none" stroke="currentColor" '
            'stroke-linecap="round" stroke-linejoin="round"><g transform="translate(12.8 12.8) scale(9.6)" '
            f'stroke-width="1.667">{paths}</g></svg>\n')


def icons(out, folder, day=None):
    table, folder = data("icons.json"), pathlib.Path(folder)
    wanted = [(language, name, icon) for language, names in table["asked"].items() for name, icon in names.items()]
    wanted += [("all", f"icon-{icon.rpartition('/')[2]}", icon) for icon in table["icons"]]
    for language, name, icon in wanted:
        set_, _, stem = icon.rpartition("/")
        if set_ in SETS:
            title, origin = SETS[set_]
            svg = (HERE / "icons" / f"{icon}.svg").read_text(encoding="utf-8")
            change = "None, a new drawing"
            if origin != OWN:
                svg, change = fit(svg), "Size and line as the other icons"
            write(out, language, name, svg, day, title=f"{title}: {stem}", alt=icon_alt(icon), origin=origin,
                  change=change, role="icon")
        elif set_:     # a drawing of our own, as la/body-albus
            kind, animal, mood = split(stem)
            person = data("people.json")[f"{set_}/{animal}"]
            svg = (HERE / "animals" / f"{icon}.svg").read_text(encoding="utf-8")
            write(out, language, name, crop(svg), day, title=f"Drawing: {person['name']['en']}",
                  alt=describe(person, mood), origin=OWN, change=changes(person), role="icon")
        else:
            write(out, language, name, (folder / f"{icon}.svg").read_text(encoding="utf-8"), day,
                  title=f"Phosphor: {icon}", alt=icon_alt(icon), origin=PHOSPHOR, change="None", role="icon")
    return len(wanted)


def main(args=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--date", default=datetime.date.today().isoformat(), help="the day in the records")
    commands = parser.add_subparsers(dest="command", required=True)
    c = commands.add_parser("people")
    c.add_argument("drawn")
    c.add_argument("out")
    c.add_argument("--only", default="", help="languages, with a comma between them")
    c = commands.add_parser("icons")
    c.add_argument("out")
    c.add_argument("--set", default=HERE / "node_modules/@phosphor-icons/core/assets/regular",
                   help="the folder of the icons")
    a = parser.parse_args(args)
    if a.command == "people":
        count = people(a.drawn, a.out, [x for x in a.only.split(",") if x], a.date)
    else:
        count = icons(a.out, a.set, a.date)
    print(f"{count} pictures with their records in {a.out}")


if __name__ == "__main__":
    sys.exit(main())
