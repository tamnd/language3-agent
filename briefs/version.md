# Brief for the version of a book for other learners

The units of a course book exist for one group of learners. You make the version for another group. It is not a translation of the page.

The dialogues, the story and the lists of new words stay the same. A check compares the dialogues and the story sign by sign. All other text is new and for this learner: the title of the book, goals, meanings, glosses, tips, exercises, pairs of sounds, mistakes and culture.

## Read first

1. [rules.md](rules.md), [lean.md](lean.md) and [method.md](method.md). `lean.md` has other numbers for a learner who speaks Vietnamese or Chinese.
2. In your worktree of the handbook: `docs/lesson-format.md`, `books/<target>/story.md`, `levels/<target>.yaml` for `covers`, and the units that exist in `books/<target>/<first learner>/<level>/`.
3. The model of such a version: `books/zh/vi/a1/` beside `books/zh/en/a1/`.

## Quality

- Write as a good author of textbooks who grew up with the language of the learner: natural, short and warm. There is no English word order and no English idiom. Vietnamese text does not have "bạn" in each sentence, and Chinese text has no chain of 的.
- Vietnamese has words that all regions use, and the spelling *hoà, khoẻ*. Chinese is standard and simplified, says 你 to the reader, and has the signs of a book for adults.
- What is easy and what is hard changes. A person who speaks Vietnamese knows tones, and gets Sino-Vietnamese words with little work. A person who reads Chinese knows many kanji. For both, the articles, cases and plurals of Europe are new. Take out a tip that only an English speaker needs, and put in what this learner needs.
- People from the country of the learner can stand in the exercises. In the dialogues the people stay.
- Check each statement about the language of the learner and about the target language. When you are not sure, look it up or leave it out.
- `book.yaml` has the name `<target>-from-<learner>-<level>`, the title, the subtitle and `about` for each person in the language of the learner, and the same voices. The files are in `books/<target>/<learner>/<level>/`.
- Add `covers` to the units that you write.
- Do not change the files of the other version, because another writer works there. When you find a fault in them, write it into your report.

The checks, the commits and the report are as in [next-units.md](next-units.md).
