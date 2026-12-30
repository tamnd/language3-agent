# Small checks for a writer

Each script reads files and prints what it finds. It changes nothing. Run a script from this repository, and give it the files of your clone of the handbook or of the courses.

| Script | What it finds |
| --- | --- |
| `word_budget.py` | The parts of a lesson that explain too much |
| `latin_stress.py` | A Latin word with the stress on the wrong syllable |
| `font_letters.py` | The letters that a font does not have |
| `shared_messages.py` | The messages of a topic that only one language uses, and two messages with the same text |

```sh
python3 tools/checks/word_budget.py ../language3-handbook/books/vi/en/a1/0*.md
python3 tools/checks/latin_stress.py amīcus tenebrae
python3 tools/checks/latin_stress.py --check ../language3-handbook/languages/la/en/03-syllables-and-stress.md
uv run --with fonttools python tools/checks/font_letters.py --for vi --for pinyin FONT.ttf
uv run python tools/checks/shared_messages.py order-food --courses ../language3-courses
```

`word_budget.py` has the limits of [briefs/lean.md](../../briefs/lean.md). It counts all words of a part, also the ones in the target language. It cannot see if a reason in the key is necessary, so read the unit too. The status is 1 when a part is too long.

`latin_stress.py` needs the long vowels with their marks. It writes the strong syllable in capital letters. With `--check` it compares the words that stand divided in a chapter, as `a-**MĪ**-cus` in a `span` with `lang="la"`. It reads `i` as a consonant at the start of a word before a vowel, and between two vowels when the first one is short, as in `maior`. In the middle of a compound word, write `j`: `conjungō`. It reads `eu` and `ui` as two syllables. It does not know the words that keep an old stress, such as `illīc`.

`font_letters.py` has sets of letters for Vietnamese, pinyin, Esperanto, Latin, Sindarin in Latin letters, and the phonetic alphabet. With `--text FILE` it also takes each letter of a file. A font that has all letters can still show a mark at a bad place, so look at a page.
