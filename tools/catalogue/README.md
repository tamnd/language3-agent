# The catalogue of all languages

`catalogue.py` makes tables with every language of the world from open data, and one page with the counts. Each language has its codes, family, countries, status, speakers, scripts and the best description. It also has a wave: when we plan to work on it. No model writes a row.

```sh
python3 tools/catalogue/catalogue.py fetch DATA
python3 tools/catalogue/catalogue.py make DATA OUT
```

`fetch` downloads about 27 MB into the folder `DATA`. It keeps a file that is there, so run it again when the connection breaks. `make` needs a few seconds, and it writes ten files `all-*.md` and the page `catalogue.md` into the folder `OUT`. Both need only Python 3.12. The same data give the same files.

| File | What it is |
| --- | --- |
| `languages.py` | Reads the sources, joins the speakers to the languages, and gives each language its wave |
| `catalogue.py` | The commands, the tables and the numbers |
| `waves.toml` | What a person decided: the languages of waves 0 to 3, the partner lane, and the numbers of the rule for wave 4 |
| `catalogue.tpl.md` | The text of `catalogue.md`, with places for the numbers such as `{{n_all}}` |
| `tables.tpl.md` | The two paragraphs at the start of each table |

## The index of the language plans

`language_index.py` reads the head of each language plan and prints one table for each wave. It also names each plan that has no checklist.

```sh
python3 tools/catalogue/language_index.py ../plans/languages
```

## Change the plan

Change `waves.toml` and run `make` again. The names there are only for the reader, and the code counts. A code that Glottolog does not have stops the program. `catalogue.md` explains the rule for wave 4. Read its lists before you use them, because the rule sees only data. Some sentences of `catalogue.tpl.md` name single languages. Read them again when you take a new version of a source.

## The sources and their licences

| Source | Licence |
| --- | --- |
| [Glottolog](https://github.com/glottolog/glottolog-cldf) 5.4 | CC BY 4.0 |
| [LinguaMeta](https://github.com/google-research/url-nlp/tree/main/linguameta) | CC BY-SA 4.0 |
| [Unicode CLDR](https://github.com/unicode-org/cldr-json) 49.1.0 | Unicode License V3 |
| [Wikipedia statistics](https://commons.wikimedia.org/wiki/Data:Wikipedia_statistics/data.tab) | CC0 1.0 |

The files that the program makes are under CC BY-SA 4.0, because LinguaMeta is in them. So they are not in this repository.

The first three sources have a fixed version in `SOURCES`, and `fetch` compares each file with its SHA-256. For a new version, change both. The table of Wikipedia changes each day, so a new download can change some places of wave 4. `catalogue.md` prints the start of the SHA-256 of each file.
