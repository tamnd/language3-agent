# Stroke data

This tool makes the files that show how to write a sign, stroke by stroke. The course books of [language3-handbook](https://github.com/tamnd/language3-handbook) keep them in `press/signs/`.

```sh
uv run tools/strokes/strokes.py ../language3-handbook/books --out ../language3-handbook/press/signs
```

It reads the lessons and takes the signs from the blocks `words`, `signs` and `strokes`. Then it writes `zh.json`, `ja.json`, `hi.json`, `ko.json` and `tengwar.json`. The Chinese signs and the kanji are only those that the lessons use. All kana, all letters of Hangul and our letters for Hindi are always there. Run it again when a lesson has a new sign. It needs [uv](https://docs.astral.sh/uv/), which gets shapely. The downloads go into `build/strokes`, and `--cache` gives another folder.

[docs/strokes.md](https://github.com/tamnd/language3-handbook/blob/main/docs/strokes.md) in language3-handbook describes the form of the files.

## Sources

| For | Source | Licence | Use |
| --- | --- | --- | --- |
| Chinese | [Make Me a Hanzi](https://github.com/skishore/makemeahanzi), `graphics.txt` | Arphic Public License | the shapes, the lines and the order |
| Japanese | [AnimCJK](https://github.com/parsimonhi/animCJK), `graphicsJa.txt` and `graphicsJaKana.txt` | Arphic Public License | the shapes, the lines and the order |
| Chinese | AnimCJK, `graphicsZhHans.txt` | Arphic Public License | only the number of strokes, as a check |
| Chinese | [Conway Stroke Data](https://github.com/stroke-input/stroke-input-data), `codepoint-character-sequence.txt` | CC BY 4.0 | only the order of the strokes, as a check |
| Japanese | [KanjiVG](https://github.com/KanjiVG/kanjivg) | CC BY-SA 3.0 | only the number, the order and the direction of the strokes, as a check |

Each source has a fixed version and a sha256 in `strokes.py`. The tool stops when a sha256 is wrong, when a sign has no data, and when the two sources of a language do not agree on the number or the order of the strokes.

## The check of the order

`order.py` compares our data with the second source. For Japanese it compares each line with the lines of KanjiVG, so it sees another order and another direction. Conway Stroke Data has only the kinds of the strokes in their order: a line to the right, a line down, a stroke to the lower left, a dot, or a stroke with a bend. So for Chinese the tool does not see it when two strokes of the same kind change places.

`strokes.py` has the few signs where the sources differ: `MIDDLE_FIRST` changes the kanji with 糸 on the left to the order of KanjiVG, `EXCHANGE` changes the Chinese sign 盖 to the order of AnimCJK and Conway Stroke Data, `AGREED` has two Chinese signs where a third source agrees with our data, and `STYLE` has the kanji with a stroke of another form.

Our changes to the data: the square has 1000 units, y goes down, the lines are smooth, and each stroke has a place for its number. AnimCJK cuts a stroke that crosses itself into pieces, and the tool joins them again. The output stays under the Arphic Public License, so keep the text of the licence beside `zh.json` and `ja.json`, and give the credit.

## Hangul

`hangul.py` has our own drawing of the 40 letters, as centre lines. `brush()` in `strokes.py` makes the shape of a soft brush from them. The order of the strokes follows two Korean pages, [geulssibang.com](https://geulssibang.com/hangul/order/) and [sandpia.com](https://sandpia.com/my-ganada/ko/stroke-order). They agree on the 14 basic consonants and the 10 basic vowels. The first page also has the rule for the double consonants and the vowels of two parts: first the left or the upper part.

## Devanagari

`devanagari.py` has our own drawing of the letters of Hindi and of the vowel signs, as centre lines. The forms follow what we saw in the font Noto Sans Devanagari. We did not copy its outlines.

A letter is a list of strokes, as in Hangul. A vowel sign stands on a pale `न`, so it is `{"under": [...], "strokes": [...]}`. The sign `ि` has no pale letter: a hand that writes it starts with its stem, before the letter, so the drawing shows the whole `नि`.

Two books give the order:

1. Central Hindi Directorate, Government of India: [देवनागरी लिपि एवं हिंदी वर्तनी का मानकीकरण](https://www.chd.education.gov.in/sites/default/files/devanagarilipiandhindivartanikamankikaran.pdf), 2024, pages 15 to 18. It has each letter in steps, with arrows. It has no vowel signs alone.
2. H. M. Lambert, [Introduction to the Devanagari Script](https://archive.org/details/in.ernet.dli.2015.57300), Oxford University Press, 1953. Pages 6 and 7 have the rule and twelve consonants, 17 to 21 have the vowels, and 24 has a consonant with its vowel signs, step by step.

For the vowel signs the second source is the vowel letter with the same mark in the first book, `आ`, `ई`, `ऐ` and `ओ`, and for `ु` the [guide of akshara-shikshaka](https://github.com/shubhattin/akshara-shikshaka), which counts how people wrote it. We also looked at the animations on Wikimedia Commons, such as [Deva-च-order.gif](https://commons.wikimedia.org/wiki/File:Deva-%E0%A4%9A-order.gif).

The rule is the same everywhere: first the part at the left, then the upright, then what stands above or below, and last the line on top. In these places the sources differ:

| Sign | One way | Another way | We draw |
| --- | --- | --- | --- |
| `े` and the mark of `ऐ` | up from the line, by the arrow of the Directorate | down to the line, in the animation | down to the line |
| `ि` | the stem before the letter, by Lambert | the letter first, in newer guides | the stem first |
| `ह` | the stem, the bar and the belly in two strokes | in one stroke, and Lambert shows both ways | one stroke |
| `ज` | the curve at the left goes from the right to the left, by the two books | the other way, in the animation | from the right to the left |

These are not there yet: `औ`, `ै`, `ौ`, `ू`, `ृ` and `ँ`, because we found only one source, or none, for the order or the direction of their parts. `ं`, because some sources write the dot before the line on top and some after it. The letters with a dot below, `ङ`, `ञ`, `ऋ` and the joined letters.

## Tengwar

There is no free stroke data for Tengwar, so `tengwar.py` has our own drawing. A letter is a list of centre lines, made from the same parts: a stem, one or two bows, and a bar. `pen()` in `strokes.py` makes the shape: the area that a flat pen covers when it moves along the line with a constant angle. So the thick and the thin parts come by themselves.

The forms and the names come from Appendix E of The Lord of the Rings. No official source gives the order of the strokes. We follow the formal book hand on [Amanye Tenceli](https://at.boktypografen.se/teng_calligraphy.htm) where it shows a letter.

To change the weight of all letters, change `EDGE` or `HAIR`.
