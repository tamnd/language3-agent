# Brief for the plan of a language or of a region

You write the plan for languages that have no course yet: one short file for each language, and one file for each region. Other people read them to decide what comes next. Your task names the region, its languages and the folder for the files.

Read first [rules.md](rules.md) and [method.md](method.md), and `levels/README.md` of the handbook for the levels and the size of a book. The table of all languages comes from [tools/catalogue](../tools/catalogue/README.md). The waves are in its file `waves.toml`.

Several writers can work in the same folder. Write only the files that your task names, and put wishes for other files into your report. Write a file as soon as it is ready, so that nothing is lost.

## The files

The folder is flat.

| File | What it is |
| --- | --- |
| `README.md` | The index, the waves, and how to use the folder |
| `all-*.md` | Every language of the world in tables. The program `catalogue.py` writes them, so nobody edits them |
| `region-<name>.md` | The map of a region: what is there, in what order, and what stops us |
| `<code>.md` | The plan of one language. The code is the short one of BCP 47: `ko` with two letters where it exists, else `yue` with three |

## The plan of one language: 300 to 500 words

Start with these lines between two lines `---`:

```yaml
code: ko
glottocode: kore1280
name: Korean
own_name: 한국어
family: Koreanic
region: east-asia
scripts: [Hang]
speakers: "NUMBER (SOURCE, YEAR)"
wave: 1            # 1 to 6, as below
tier: T3           # the goal of this wave
highest: c2        # the highest level that is honest
near: [ja]         # languages of our plan that help a learner
partner: no        # yes: it starts only with a partner of the community
```

Then use exactly these headings, so that a program can read all files:

1. `## Why and for whom`: two or three sentences. Who learns it, and what is missing today?
2. `## Which variety`: the one that we teach, the ones that we only show, and why.
3. `## Sounds and writing`: what is hard for people who speak English, Vietnamese and Chinese. The script, its direction, how the learner writes it by hand, and a font with an open licence.
4. `## What shapes the course`: 5 to 8 points of the grammar that decide the order of the units. Each has one short true example with a gloss and the meaning, when you can check it in a source. When you cannot, describe the point with no example.
5. `## Levels`: a table with the level, the books, the frame or examination beside it, and what is special. Say where the levels end and why. When no standard exists, use our own levels `f1` and `f2`.
6. `## Data and sources`: open data with their licence (dictionary, corpus, frequency, audio, voices), a grammar, and the two or three best books or courses by reviews. Each has a link that you opened, or the words "not checked".
7. `## People and permission`: who must read, where to find a partner, and what is sensitive.
8. `## First book`: the place and the idea of the story in two or three sentences, the first three units in one line each, and the hardest unit.
9. `## Checklist`: 6 to 10 boxes `- [ ]`, each a thing that one can see as complete. Each language has these: a reader with a name, `languages/<code>/` in language3-courses, `levels/<code>.yaml`, the story, units 1 to 3, a voice with an open licence, and a second read. This list becomes an issue.

| Tier | What the learner gets |
| --- | --- |
| T0 | A profile page: names, family, places, how well the language is described. It teaches nothing |
| T1 | First contact: the sounds and about 100 words, and no level |
| T2 | A starter course |
| T3 | A course to about A2 |
| T4 | A course to B1, then to B2 |

## The region: 600 to 1,200 words, and tables

- One paragraph: how many languages, the families, the scripts, and the law and politics that a course must respect. Use neutral names. Where people dispute a name, give both.
- A table of the languages with a plan: code, name, speakers, script, wave, highest level, and why it has this place in the order.
- A table of the next languages: every living language with about 1 million speakers or more, and smaller ones with strong institutions. Columns: name, code, speakers with the source, script, state of the data, wave or partner lane, and the language that helps to learn it.
- The small languages: their groups, their number, the bodies of the communities, and what a T0 page or a T1 page can honestly do.
- The best order inside the region with reasons, and what one language gives to the next: script, words, grammar.
- What you did not find or did not check.

## The waves

| Wave | What | It opens when |
| --- | --- | --- |
| 0 | The languages that have books now, as in `waves.toml` | Open now |
| 1 | The next languages in `waves.toml` | Wave 0 has its first units in a release, and the maintainer decides it |
| 2 | More languages in `waves.toml` | Each one has a reader with a name |
| 3 | The last languages in `waves.toml` | Partners or paid readers |
| 4 | The next languages by the rule of the catalogue | Partners use our tools |
| 5 | Pages of first contact | A community asks for them and says yes |
| 6 | A profile page for every language | A program makes them from the catalogue |

You can propose a better wave for a language. Give the reason in the file of the region.

## Quality

- Open the sources. A number needs a source and a year. When sources disagree, say so. Do not invent a link, a book, a review, a licence or an example.
- A model writes weak sentences in most languages of the world. For each language, say how much a program can draft, and from where only people write.
- No language is "primitive", "exotic" or "dying". A small language belongs to the people who speak it. A language of the partner lane gets no course before its community says yes.
- Use tables and short sentences.

## Report

Write less than 300 words: the files, the five most important results, what you could not check, and wishes for the plan.
