# language3-agent

The tools of Language 3.0. The program `lhb` checks the course data, prepares a unit for its readers and builds packs, pages and books.

Language 3.0 is a free and open way to learn a language. It has a path of small units, a handbook that explains the grammar, stories with the same people in each unit, and data that other projects can use. The first languages are Vietnamese, English, Chinese and Japanese, for people who speak English or Vietnamese.

## State

Work in progress. The commands and the format can change before v1.0.

## Install

`lhb` needs Python 3.12 or later. Each release has a wheel:

```sh
uv tool install https://github.com/tamnd/language3-agent/releases/download/v0.0.1/lhb-0.0.1-py3-none-any.whl
```

## Use

Go to a copy of [language3-courses](https://github.com/tamnd/language3-courses) and run a command there.

| Command | What it does |
| --- | --- |
| `lhb check` | Finds mistakes in all course files |
| `lhb check vi vi-from-en` | Shows only the mistakes of one language and one pair |

The program has no rule for one language by name. It reads the rules from `language.yaml`, so a new language needs no change of the program.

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

## Help

You can help without code. A person who grew up with a language can read one unit in one or two hours. Look at the issues with the label [no-code](https://github.com/tamnd/language3-agent/labels/no-code), and read [CONTRIBUTING.md](CONTRIBUTING.md).

## Licence

MIT ([LICENSE](LICENSE)).
