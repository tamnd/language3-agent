# language3-agent

The tools of Language 3.0. The program `lhb` checks the course data, prepares a unit for its readers and builds packs, pages and books.

Language 3.0 is a free and open way to learn a language. It has a path of small units, a handbook that explains the grammar, stories with the same people in each unit, and data that other projects can use. The first languages are Vietnamese, English, Chinese, Japanese, Esperanto, Latin and Sindarin, for people who speak English, Vietnamese or Chinese.

## State

Work in progress. The commands and the format can change before v1.0.

## Install

`lhb` needs Python 3.12 or later. Each release has a wheel:

```sh
uv tool install https://github.com/tamnd/language3-agent/releases/download/v0.0.2/lhb-0.0.2-py3-none-any.whl
```

## Use

Go to a copy of [language3-courses](https://github.com/tamnd/language3-courses) and run a command there.

| Command | What it does |
| --- | --- |
| `lhb check` | Finds mistakes in all course files |
| `lhb check vi vi-from-en` | Shows only the mistakes of one language and one pair |
| `lhb new language ko --name 한국어 --english Korean --iso kor --script Kore` | Makes the files of a new language, with good first values for its script and a list of the points of grammar to choose |
| `lhb new unit ko a1-u01` | Makes a unit of a language |
| `lhb new topic order-food` | Makes a topic: the ideas, the messages and the situations that all languages share |
| `lhb new texts ko` | Makes the texts for learners who speak a language, with one empty text for each idea, message and situation |
| `lhb join ko-from-en` | Prints the course of one pair as JSON |
| `lhb join --out build` | Writes one JSON file for each pair into a folder |
| `lhb reader ko a1-u01 --out page.html` | Makes a page for a person who speaks the language. The person reads each line of the unit and says if it is natural |
| `lhb reader ko a1-u01 --from en --out page.html` | Makes the same page for the texts that learners read in their language |
| `lhb reader --take answers.json` | Shows what the reader wants to change, with the file and the line |
| `lhb voice ko a1-u01` | Lists the clips that a unit needs: each word and each sentence |
| `lhb voice ko a1-u01 --voice s-f1.yaml --out audio --engine COMMAND` | Makes the clips with an engine of your choice, checks each clip, and writes a record for each |
| `lhb pack ko-from-en --out packs` | Makes the files that the app downloads: the course, the audio of each unit, and an index with the size, the SHA-256 and the licence of each file |
| `lhb book ko-from-en --out books` | Makes the course of a pair as a book, as EPUB and as PDF |
| `lhb export ko-from-en --anki --csv` | Makes a deck for Anki and a table as CSV, with each word and each sentence of the course |
| `lhb status ko` | Shows what is there, what is missing, how much a unit shares with other languages, and the next step |

You can run a `new` command again at any time. It adds only what is missing and does not change your text. For example, add ten ideas to a topic and run `lhb new texts ko` again. The file then gets ten empty lines, and each line has a comment that says what to write.

A pair, as Korean for English speakers, needs no file. The words of a language point to shared ideas, and each language of learners has one text for each idea. `lhb join` puts the two together. So 200 languages need 200 sets of texts and not 39,800.

The page of `lhb reader` is one HTML file. It works on a phone, needs no network and no account, and sends nothing. The reader saves a file with the answers and sends it to you. `lhb reader --take` does not change the course. When the reader agrees with all lines, add `--sign` to write their name and the state `read` into the unit. The words of the page itself are in `lhb/page/ui`, with one small file for each language.

`lhb pack` takes only units that a person has read. With `--preview` it takes all units, and each file says that it is a preview. A language can name its licence in the field `licence` of `language.yaml`, with its own file `LICENSE`. The book, the deck and the text about the licence in the pack then name it. This file can also have limits and credits, so the pack always has its text. One pack has one licence, and the command stops when a text has another one. The licence of the course is the line `SPDX-License-Identifier:` in the file `LICENSE` of the courses. When this line is not there, the pack names no licence and carries the text of `LICENSE`. The name of a pack has the hash of the file, and the same data always gives the same bytes. With `--audio FOLDER`, each folder such as `ko/a1-u01` has the clips and the file `records.yaml` with one record for each clip. [lhb/record.json](lhb/record.json) describes a record. With `--strokes FOLDER`, the pack of a language with characters also has a file that shows how to write them. The folder is `strokes` of [language3-data](https://github.com/tamnd/language3-data), and the field `languages` of each `source.json` there says which languages it is for. The file has the credit and the full licence of its source, and its licence is not the licence of the course.

## Clips of speech

`lhb voice` has no engine and chooses no voice. An engine is a program on your computer, and a small script can connect it. The voice is a file such as `s-f1.yaml`, and [lhb/speaker.json](lhb/speaker.json) describes it:

```yaml
id: s-f1
lang: ko
kind: synthetic
engine: name-of-the-engine-and-model@1.0
licence: CC-BY-4.0
```

`--engine COMMAND` starts one time. It reads one line of JSON for each clip, with `text`, `lang`, `variety`, `voice`, `readings` and `out`. It writes each clip as a WAV file with one channel to the path `out`, and ends with the status 0. The value `variety` can be `null`, and `readings` has the pronunciation for each word when the unit has it, as pinyin.

`--recogniser COMMAND` also starts one time. It reads lines of JSON with `file` and `lang`. For each clip it prints one line of JSON with `file`, the `text` that it heard, and `engine`: its own name and version. It prints nothing else.

Each clip gets five checks:

| Check | What it finds |
| --- | --- |
| `length` | Speech that is too short or too long for its text |
| `silence` | A long silence before, after or inside the speech, or a clip with no sound |
| `loudness` | A clip that is too quiet, too loud or clipped |
| `ends` | A clip that starts or stops in the middle of a sound |
| `recognised` | Other words than the text. Without a recogniser, and for a text with fewer than 6 letters, the result is `not run` |

The limits are in [lhb/voice.json](lhb/voice.json), each with its reason. The checks find technical faults, and not all of them: a cut in a soft moment of the speech can pass. They do not say that a voice sounds natural, so a person who speaks the language must hear it.

The clips and `records.yaml` are in a folder such as `audio/ko/a1-u01`. A second run makes only the clips that are missing, have a new text or a new engine, or failed a check. When a clip is good and a check is wrong, write the name of the person who heard it into `listener`. `lhb pack` refuses a clip with a failed check and no listener.

A clip can also be the voice of a person. Then the file has `kind: person`, `release` (where the person agreed) and `made` (the day), and no `engine`. Put the WAV files into the folder and run the command without `--engine`.

## Books

The command `lhb book` needs two more packages, so install `lhb[book]`. The option `--text FOLDER` puts chapters in Markdown before the course, and the pair is not necessary then. The first use downloads the fonts, and `lhb` compares each font with its sha256. The same input gives the same bytes. The state of the text is on the first page.

`lhb export` takes all units, and each card and each row says when no person has read its unit. The deck has two cards for each word and each sentence: from the text to the meaning, and from the meaning to the text. A card shows the reading above the text, plays the clips, and has the credits below. A word with no meaning, such as a name, is only in the table. The licence is the text `licence` in the file of `--labels`, as in the books. When this text is not there, it is the line `SPDX-License-Identifier:` in `LICENSE`. When this line is not there, the deck says that the licence is not chosen yet. With `--audio FOLDER` the clips go into the deck, and the folder is the same as for `lhb pack`. The table has only the paths of the clips.

You can import a new deck over an old one. Anki changes the notes, adds the new ones, and keeps the progress of the learner. It changes a note only when the new deck has a later date. The date is the time of the last commit in the courses, or the day of `--date 2027-01-31`. So when you add clips and the courses have no new commit, give a later `--date`. Do not change the name of the deck in Anki, because Anki finds the deck by its name. The same input and the same date give the same bytes.

The table is UTF-8 with a mark at the start, so that a spreadsheet finds the right letters. A spreadsheet runs a cell that starts with `=`, `+`, `-`, `@`, a tab or a new line as a formula. The table has the sign `'` before such a cell, so the cell stays a text. A program that reads the table removes one `'` when one of these signs comes after it. In Python, read the table with the encoding `utf-8-sig`.

The program has no rule for one language by name. It reads the rules from `language.yaml`, so a new language needs no change of the program. The tests make a language that does not exist to prove this.

## Other tools

[tools/strokes](tools/strokes/README.md) makes the data that shows how to write Chinese and Japanese signs, the letters of Hangul and Hindi, and Tengwar letters, stroke by stroke. The books of [language3-handbook](https://github.com/tamnd/language3-handbook) use it. It is not a part of `lhb`.

## The repositories

| Repository | Content |
| --- | --- |
| [language3](https://github.com/tamnd/language3) | The website of Language 3.0, and the place where the work is planned |
| [language3-courses](https://github.com/tamnd/language3-courses) | The courses of Language 3.0 as data |
| [language3-handbook](https://github.com/tamnd/language3-handbook) | The books of Language 3.0 |
| [language3-data](https://github.com/tamnd/language3-data) | Open language data of other projects that is under share-alike terms, with its sources, its licences and the scripts that fetch it |
| [language3-agent](https://github.com/tamnd/language3-agent) | The tools of Language 3.0 |
| [language3-app](https://github.com/tamnd/language3-app) | The app of Language 3.0 and its engine |

The plan of the work is in the [milestone issues of tamnd/language3](https://github.com/tamnd/language3/issues?q=is%3Aissue+label%3Akind%2Ftracking).

The folder [tools/](tools/README.md) has the scripts for the people who make Language 3.0: the plan, the issues, the pull requests, the releases, the pictures of the books, and the sound of the lessons ([tools/audio/](tools/audio/README.md)). You do not need them to use `lhb`.

## Help

You can help without code. A person who grew up with a language can read one unit in one or two hours. Look at the issues with the label [no-code](https://github.com/tamnd/language3-agent/labels/no-code), and read [CONTRIBUTING.md](CONTRIBUTING.md).

## Licence

MIT ([LICENSE](LICENSE)).
