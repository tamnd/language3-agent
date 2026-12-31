# The tools for the pictures

Language 3.0 has no photos. A person is a line drawing, black on white, and a word can have one small icon. These scripts make both on your own computer, and they write one record for each picture. They send nothing to a server, and nothing comes from a random choice.

| File | What it is |
| --- | --- |
| `avatars.mjs` | Draws each person of `people.json` with the library DiceBear and the set Notionists |
| `records.py` | Cuts the pictures to size and writes a record for each. It also copies the icons |
| `sheet.py` | Puts all people on one sheet, so you can compare them |
| `people.json` | The people of the books: the name, a short text about the look in three languages, and the parts of the drawing |
| `moods.json` | The parts that change when a person is happy or surprised |
| `own.json` | Parts that the set does not have: a bald head, a tunic, an apron, headphones, helmets, a towel, a bow tie, lines of age and more |
| `animals/` | The raven and the cat, drawn in the same line |
| `icons.json` | The icon for each word, and what the icon shows in three languages |
| `icons/` | The icons that Phosphor does not have: from Lucide, from Tabler, and our own |

## Make the pictures

You need Node (we use version 26), Python 3.12 or later, `uv`, and the program `rsvg-convert` of librsvg.

```sh
cd tools/pictures
npm ci
node avatars.mjs drawn
uv run --with pillow python records.py people drawn pictures
uv run --with pillow python records.py icons pictures
uv run --with pillow python sheet.py pictures people.png
```

The folder `pictures` then has one folder for each language, and `all` for the pictures that each book can use. A person has `body-NAME.svg`, `face-NAME.svg`, `face-NAME-happy.svg` and `face-NAME-surprised.svg`. The record of a picture has the same name and ends with `.yaml`. Do not commit `drawn` and `pictures` here: the pictures of a book are in the repository of the lessons.

## Add or change a person

Write the person into `people.json`. The key is the language of the book, a slash, and the name in small Latin letters. In `parts`, the value is the name of the part in the set, as `"hair": "54"`. The page of the set shows all parts: <https://www.dicebear.com/styles/notionists/>. Look at it, but make the pictures only with this script. The page would get the choices that you make there.

- `light` makes the hair white with a black line, for blond and for grey hair. The set has only black hair.
- `lightBeard` makes the beard white in the same way. `darkHat` makes the cap (`"hair": "hat"`) black.
- `own` adds parts from `own.json`, as `apron`, `glasses-up` (glasses on the hair) or `helmet`. Lines of age are `lines`, `cheeks` (only at the mouth) and `eye-lines` (only at the eye). `LAYER` in `avatars.mjs` says where each part lies, and `OWN_PARTS` in `records.py` names it in the record. Write a new part in all three files. A part with a name as `hair-bald`, `body-tunic` or `eyes-closed` takes the place of a part of the set: write `"hair": "bald"` in `parts`.
- `child` makes the body narrow and puts the face lower in the head. `size` makes the whole person smaller or larger, as 0.8 for a child.
- `same` names the other entry when one person has two names in a book, as `en/daughter` and `en/hazel`. Both get the same drawing.
- `moods` changes a part for one mood of this person.

Then make the sheet and look at it in the size of the book. Two people in one book must be different in the hair and in the clothes, because the reader sees a head of 13 mm. Draw a person and not a type: no part may make fun of a people. When the set has nothing that fits, take neutral clothes.

## Use the pictures in a book

- Print all bodies in one scale, as 0.06 mm for each unit of the drawing. A body is then 80 to 90 mm high. With one height for all, a person with a raised hand looks too small.
- A drawing has no ground. Put a white circle or a white area behind it on a dark page.
- The text `alt` of the record is for a reader who does not see the picture. When the name of the person or the word stands next to the picture, leave the text empty in the page.

## Icons

An icon shows only a thing that one can see. When no icon fits, the word has no picture. A wrong icon teaches a wrong word. For example, the set has a logo of a company with an apple, and we do not use it for the word "apple".

When Phosphor does not have the thing, look for it in Lucide and then in Tabler. Put the file into `icons/lucide/` or `icons/tabler/` without a change. `records.py` gives it the size and the line of the Phosphor icons. In `icons.json` its name has the set in front, as `lucide/apple`.

When no set has the thing, draw it and put it into `icons/own/`. The drawing is 256 units wide and high, with an edge of about 16 units, a line of 16 units and round ends. Then look at it beside the other icons at a height of 10 mm.

The icons use the colour of the text (`currentColor`).

## Licences

| Part | Author | Licence | Source |
| --- | --- | --- | --- |
| Notionists | Zoish | CC0 1.0 | <https://heyzoish.gumroad.com/l/notionists> |
| DiceBear | Florian Körner | MIT for the code | <https://github.com/dicebear/dicebear> |
| Phosphor Icons | Phosphor Icons | MIT | <https://github.com/phosphor-icons/core> |
| Lucide | Lucide Icons and Contributors | ISC | <https://github.com/lucide-icons/lucide> |
| Tabler Icons | Paweł Kuna | MIT | <https://github.com/tabler/tabler-icons> |
| `own.json`, `animals/` and `icons/own/` | the makers of Language 3.0 | CC0 1.0 | this folder |

MIT and ISC ask for the licence text next to the copies. Put the file `LICENSE` of `@phosphor-icons/core`, of `icons/lucide/` and of `icons/tabler/` next to the icons. The versions in `package.json` are fixed, because the parts of a person change with a new version of the set. DiceBear 11 cannot read this version of the set.
