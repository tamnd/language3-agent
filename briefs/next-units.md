# Brief for the writer of the next units

You write units of a course book that people love to use. The first three units exist, and they set the level.

## Read first, in this order

1. [rules.md](rules.md), [lean.md](lean.md) and [method.md](method.md). The limits there are hard.
2. In your worktree of the handbook: `docs/lesson-format.md`, `books/<target>/story.md` and `levels/<target>.yaml`. The story has the plan of all units with the people, words, patterns and surprises. The level file has the names for `covers`.
3. The part for your language in `levels/audit-a1.md`. It says what to change in the plan. Do it, and correct `story.md` too.
4. Units 1 to 3 of your book in `books/<target>/<learner>/a1/`. A language with levels of our own, such as Sindarin, has `f1` there.

## Quality

- The scene lives: a small problem, a thing that a person wants, a mistake, a joke that works in the target language, and a last line that makes the reader turn the page. The learner smiles once in a unit.
- Correct and natural language is the first rule. Look up each form that you are not sure of in a dictionary, a grammar or a corpus. When you cannot check it, choose another sentence.
- One main pattern. 10 to 14 new words to use, and about 16 more only to understand. These have a gloss and stand in small sets, in real things.
- Each new word comes at least 3 more times in its unit, and again in the next unit. Most of the text is made of old words.
- Few words explain. The meaning comes first, then the examples, then one line of rule. Half of the exercises ask the learner to produce from memory. The last exercise mixes old and new.
- The kind of exercise, the kind of `real` thing and the shape change from unit to unit. No unit is a copy of the last one.
- `recall` asks for things from the unit before, and from two or three units before.
- `covers: [...]` stands in the head of each unit. Add it to units 1 to 3 of your book when it is not there.
- No photos. A word for a thing that a person can see can have an icon in its fourth field. Take one from the folder that your task names, and copy the picture and its record: `pictures/<target>/<word>.svg` and `.yaml`. When no icon fits, use none.
- A new person in a dialogue needs an entry in `people` of `book.yaml` and a face, `pictures/<target>/face-<key>.svg`. With no face, the page shows a letter. Name these persons in your report.

## Check after each unit

- `python3 tools/checks/word_budget.py FILE` counts the words, and `python3 scripts/style.py FILE` in the handbook checks the style.
- `python3 tools/preview/preview.py book WORKTREE books/<target>/<learner>/<level> --last 16` checks the form, the level and the method, and shows the last pages. Look at the pages of each unit one time. `press.check` and `press.levels` must have 0 faults. A line of `press.method` with `look:` is only a hint. Make one book at a time, because other people use the same host.
- Read the unit two times: as a strict editor who grew up with the language, then as a tired beginner after work. Correct what they find.

Commit each unit when it is good, with only your files. Do not change `press/`, `scripts/` or `docs/`. Add the change note `changes/<branch>.md` with one line `- Added: ... .`.

## Report

Write less than 300 words: the commits, the places where the language is not certain, the facts that you could not check, the faults of the design, and the persons with no face. Answer one question honestly: is the last unit as good as unit 1?
