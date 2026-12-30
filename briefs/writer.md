# Brief for the writer of a new course book

You write the first three units of a course book that people love to use. The bar is the best printed courses, and not a list of phrases. Each lesson is a joy, trains all skills, and is never too much.

## Read first, in this order

1. [rules.md](rules.md): the rules for everybody.
2. `docs/lesson-format.md` in your worktree of the handbook: the form of a lesson, the six steps and the limits.
3. [method.md](method.md) and [lean.md](lean.md): what a unit must do, and the limit for the words. Both are as important as the form.
4. A unit that is complete, such as `books/vi/en/a1/01.md`, and its `book.yaml`. Look also at its pages: `python3 tools/preview/preview.py book WORKTREE books/vi/en/a1`.
5. In [language3-courses](https://github.com/tamnd/language3-courses), the files of your language: `plan.yaml` with the goals of the 20 units, `sounds.yaml` and `units/`. In the handbook, the chapters about the sounds in `languages/`. Use the goals of the plan. The handbook has `levels/<target>.yaml`, the list of what a level holds. You can change the people when you have a better story.

## What you make

- `books/<target>/<learner>/<level>/book.yaml` with 2 to 4 people. Each one wants something, has a fault and has a secret.
- `books/<target>/story.md`: the plan of the whole first book. It has the people, the place, and one line for each of the 20 units: what happens, the new pattern, the new words, the sound, the kind of `real` thing and the surprise. Other writers use it at the same time as you, so it must be exact. Each unit uses words of the units before.
- The units `01.md`, `02.md` and `03.md`, each one complete. `covers: [...]` in the head of a unit names the points of `levels/<target>.yaml` that it teaches.
- `pictures/<target>/wanted.yaml`: `face-<person>` and `body-<person>` for the people, and icons for things that a person can see.
- A change note `changes/<branch>.md`.

## Quality

- Correct language is the first rule. Look up each form that you are not sure of in a dictionary, a grammar or a corpus. Each sentence must be natural for this person, at this age and in this place.
- The scene has life: a small problem, a mistake, a joke that works in the target language, a thing that a person wants. A learner smiles once in a unit and wants to read the next one.
- The reader can speak on the first evening. The first dialogue is short and true.
- Vary the exercises: match, choose, order, correct the mistake, answer for yourself, find the word that does not belong, listen and number, change the story. The units are not copies of the shape of one unit.
- The content does the work, and not the boxes. Use a block only when it helps to learn. A unit with no `smile` and no `big` is good.
- After each step the reader can do one thing more. Cut each sentence that does not help with it.
- A fact on the page about life needs a source that you opened. Put it into `sources` when it is not common knowledge.
- Do not copy from a book.

Read each unit two times after you wrote it: first as a strict editor who grew up with the language, then as a tired beginner who learns alone after work. Correct what they find.

## Check

- `python3 tools/checks/word_budget.py books/<target>/<learner>/<level>/0*.md` counts the words.
- `python3 tools/preview/preview.py book WORKTREE books/<target>/<learner>/<level>` checks the form, the level and the method, and makes the pages. Look at the sheet, and at single pages with `--pages 4-9 --dpi 110`.

Do not change `press/`, `scripts/` or `docs/`. When the design has a fault, or when you need a form that does not exist, use a near one and write it into your report.

Commit each unit when it is good, and unit 1 first, so that others can start with it.

## Report

Write less than 400 words: the commits, what is not certain in the language, the facts that you could not check, and the faults of the design.
