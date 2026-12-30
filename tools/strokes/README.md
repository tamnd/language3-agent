# Stroke data

This tool makes the files that show how to write a sign, stroke by stroke. The course books of [language3-handbook](https://github.com/tamnd/language3-handbook) keep them in `press/signs/`.

```sh
uv run tools/strokes/strokes.py ../language3-handbook/books --out ../language3-handbook/press/signs
```

It reads the lessons and takes the signs from the blocks `words`, `signs` and `strokes`. Then it writes `zh.json`, `ja.json` and `tengwar.json`. The files have only the signs that the lessons use. Run it again when a lesson has a new sign. It needs [uv](https://docs.astral.sh/uv/), which gets shapely. The downloads go into `build/strokes`, and `--cache` gives another folder.

[docs/strokes.md](https://github.com/tamnd/language3-handbook/blob/main/docs/strokes.md) in language3-handbook describes the form of the files.

## Sources

| For | Source | Licence | Use |
| --- | --- | --- | --- |
| Chinese | [Make Me a Hanzi](https://github.com/skishore/makemeahanzi), `graphics.txt` | Arphic Public License | the shapes, the lines and the order |
| Japanese | [AnimCJK](https://github.com/parsimonhi/animCJK), `graphicsJa.txt` and `graphicsJaKana.txt` | Arphic Public License | the shapes, the lines and the order |
| Chinese | AnimCJK, `graphicsZhHans.txt` | Arphic Public License | only the number of strokes, as a check |
| Japanese | [KanjiVG](https://github.com/KanjiVG/kanjivg) | CC BY-SA 3.0 | only the number of strokes, as a check |

Each source has a fixed version and a sha256 in `strokes.py`. The tool stops when a sha256 is wrong, when a sign has no data, and when the two sources of a language do not have the same number of strokes.

Our changes to the data: the square has 1000 units, y goes down, the lines are smooth, and each stroke has a place for its number. AnimCJK cuts a stroke that crosses itself into pieces, and the tool joins them again. The output stays under the Arphic Public License, so keep the text of the licence beside `zh.json` and `ja.json`, and give the credit.

## Tengwar

There is no free stroke data for Tengwar, so `tengwar.py` has our own drawing. A letter is a list of centre lines, made from the same parts: a stem, one or two bows, and a bar. `pen()` in `strokes.py` makes the shape: the area that a flat pen covers when it moves along the line with a constant angle. So the thick and the thin parts come by themselves.

The forms and the names come from Appendix E of The Lord of the Rings. No official source gives the order of the strokes. We follow the formal book hand on [Amanye Tenceli](https://at.boktypografen.se/teng_calligraphy.htm) where it shows a letter.

To change the weight of all letters, change `EDGE` or `HAIR`.
