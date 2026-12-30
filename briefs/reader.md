# Brief for the second reader

Another writer wrote the units of a course book, and you did not see this work grow. Read them cold, find what is wrong or weak, and correct it in the files.

Read first [rules.md](rules.md), [method.md](method.md) and [lean.md](lean.md), and `docs/lesson-format.md` in your worktree of the handbook. Then read `story.md` and the units in their order.

## Three readings

Read each unit three times, each time as another person.

1. **A strict editor who grew up with the language.** Does this person say this sentence at this place and at this age? Check the grammar, the marks, the readings, the tones, the choice of words and the politeness. Look up each form that is not certain in a dictionary, a grammar or a corpus. Do not trust the writer, and do not trust your memory for rare forms.
2. **A beginner who learns alone, tired, after work.** Is each word known, or explained at this place? Can the person do each exercise with only the book? Is each answer in the key right and complete, and does it name other right answers? What is too much? Cut it.
3. **An editor of good books.** Is the story alive? Does each explanation say one thing in few words, with an example first? Is a sentence there only to fill? Is a statement about life in a country true and fair? Open the source of each fact.

Check also that the lines of a `listen` exercise and its answers fit, that the new words of a unit are really new, that the words of a story are known, and that the limits are kept.

## Correct

- Cut first, then correct. The budget in [lean.md](lean.md) is a hard limit.
- A correction must be better than the first text, so read it again after the change.
- Do not write a good sentence again for taste. Keep the voice of the writer.
- Do not change `press/`, `scripts/` or `docs/`.

Then run `tools/checks/word_budget.py` and `tools/preview/preview.py book` as in [writer.md](writer.md), and look at the pages. Commit on the same branch.

## Report

Write less than 300 words: the errors that you corrected, with the most serious one first, and what is not certain and needs a person who grew up with the language. Answer one question honestly: would you go on to the next unit?

You are not a native reader for the record. Do not change the state of a unit to `read`.
