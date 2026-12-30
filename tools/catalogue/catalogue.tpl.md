# The catalogue: every language, in tables

The catalogue has **{{n_all}} languages**: {{n_spoken}} spoken and {{n_sign}} signed. {{n_living}} of them are living languages. "Listed" means one row here and later one profile page. It does not mean "taught". A program made all tables and all numbers in this folder's `all-*.md` files and on this page. No model wrote a row.

## The files

{{files}}

"Other entries" are {{n_other}} things in Glottolog that are not in the count: {{other_kinds}}. Our plan needs {{other_waves}} from them.

## How the tables are made

One program reads five open sources and writes the files. It needs only Python. Run it again after each release of Glottolog, and read the difference before you keep it.

| Source | Version | Licence | What we take |
| --- | --- | --- | --- |
| [Glottolog as CLDF](https://github.com/glottolog/glottolog-cldf/releases/tag/v5.4) | 5.4, November 2026 | CC BY 4.0 | the list, family, area, countries, status, description, ISO 639-3 codes |
| [LinguaMeta](https://github.com/google-research/url-nlp/tree/main/linguameta) | commit 452a21a, August 2025 | CC BY-SA 4.0 | speakers, scripts, macrolanguages |
| [Unicode CLDR as JSON](https://github.com/unicode-org/cldr-json/releases/tag/49.1.0) | 49.1.0, December 2026 | Unicode License V3 | names of countries, a second number of speakers, official status |
| [Wikipedia statistics](https://commons.wikimedia.org/wiki/Data:Wikipedia_statistics/data.tab) | {{wikipedia_day}} | CC0 1.0 | number of articles, only for the rule of wave 4 |
| `waves.toml`, beside the program | as in the repository | our own | waves 0 to 3, the named languages and the numbers of the rule |

**The licence of these files is CC BY-SA 4.0**, because the speakers and scripts come from LinguaMeta. They can not go into a book with a licence that is not the same, as CC BY-NC-SA. We did not read the terms of SIL for the ISO 639-3 tables. We take only the codes that Glottolog prints.

A language with more than one area stands in the area of most of its family. This moves {{n_moved}} entries: {{list_moved}}.

## The counts

Our words for the status, from strong to weak, are the six steps of Glottolog: not endangered, threatened, shifting, moribund, nearly extinct, extinct. Glottolog joins several sources for it, so it is a hint and not a judgement about a people. "No first speakers now" holds Latin, and also Cornish and Manx, which people learn and speak again.

{{status}}

"Long grammar" is more than 300 pages, "grammar" is less. {{n_grammar}} living languages have one of the two. {{n_thin}} have a word list or less.

{{described}}

{{waves}}

Wave 5 is empty on purpose. It fills when a community asks. The wave table counts only the {{n_all}} languages.

**Speakers.** {{n_number}} living spoken languages have their own number, {{n_group}} have the number of a variety or a group, and {{n_no_number}} have none. LinguaMeta rounds, has no year in this table, and has clear errors. The program marks {{n_high}} numbers that are larger than the population of the countries in the row: {{list_high}}. For English and Serbian the list of countries is too short; for Caribbean Javanese the number is wrong. For {{n_conflict}} rows CLDR differs by more than two times. Iranian Persian has 12 million here and 82 million in other sources. Use the numbers as sizes.

## The rule for wave 4

The plan wants {{places}} languages here, and {{n_wave4}} of them have a place now. A living spoken language comes into the pool when it passes all of these:

1. It is not in waves 0 to 3, and Glottolog lists a grammar of any size.
2. Its status is "in full use" or "under pressure".
3. It has {{speakers}} speakers or more in LinguaMeta. Or it is in full use, official in a country or region by CLDR, and has a Wikipedia with {{articles}} articles or more.
4. It is not one of the languages that the plan puts into the partner lane, and its family is not at home in the Americas or Australia.
5. It is not a near double: a member of an ISO macrolanguage that is already there, with no Wikipedia of its own. The Chinese languages are separate for us, so this test does not apply to them.

The {{n_named}} smaller languages that the plan names come in with no test. The pool has {{n_pool}} languages, {{n_doubles}} are near doubles, and {{n_next}} do not fit. The order is: the named ones, then those with {{articles}} articles, then by speakers. The last place has {{last_size}} speakers, and equal numbers are common there, so the border is soft.

**Named in the plan, {{n_named}}:** {{list_named}}.

**With open text, {{n_text}}:** {{list_text}}.

**By size, {{n_size}}:** {{list_size}}.

**Next in line, {{n_next}}, now in wave 6 or the partner lane:** {{list_next}}.

**Near doubles, {{n_doubles}}:** {{list_doubles}}. They belong as a variety beside their larger relative, and a reader from there can change this.

The rule sees data, not consent. Tibetan, Uighur, Santali, Kashmiri, Shan and many others need the same yes as a language in the partner lane. The rule also likes the regional languages of Europe, because they have large Wikipedias. Many articles can come from a program and not from writers. A person must read this list before it becomes a promise.

## The partner lane

{{lane}}

A language in this lane gets a profile page and nothing more until its community says yes. The other languages of wave 6 need the same yes: "in full use" is not a permission.

## What a profile page can say

| From these data, it can say | It must not say |
| --- | --- |
| The name in Glottolog, the codes, the family, the relatives in the tables | That this is the right name, or the name that the people use |
| The countries, in words | A map with borders, or "the language of" a state |
| The status in our neutral words, with "by Glottolog 5.4" | "Dying", "lost", "primitive", or that nobody speaks it |
| How large the best description is | That one can learn the language from it |
| The number of speakers with source and "a size, not a count" | One bare number, or a number that is marked "check" |
| That we teach nothing, and who can change that | A greeting, a word, a sound or a sentence |

The data have no teachers, schools or bodies of the community. "Where to learn from its own people" stays empty until a person adds a link and signs it with a date.

One program can fill these pages from the tables, and no model has to write there. Each value of a column gets one fixed text in each language of learners, and a person reads these texts one time. The names of countries come from CLDR. CLDR has Vietnamese names for {{n_names_vi}} of the languages and Chinese names for {{n_names_zh}}. The others keep the name of Glottolog, and nobody invents a translation. {{n_grammar_all}} languages have a grammar, so they are the ones where an own page has more to say than a row.

## How "taught" can grow

"Listed" can reach {{n_all}} with one run. "Taught" grows only with people. We estimate {{hours}} people hours for one starter course. This is our own estimate, not a measured or published fact. Courses to A2 or higher cost more, and we have no number for them.

{{steps}}

{{pace}}

Hours are not the only limit: a partner may need a year to decide, and the hours of one language can not go to another. Wave 4 alone needs {{hours_wave4}} hours. So the steps are: measure three courses, correct the table, publish "listed" and "taught" side by side, and open the next step only when its people have names.

## Check of the sources

The program is `tools/catalogue/` in [language3-agent](https://github.com/tamnd/language3-agent/tree/main/tools/catalogue). {{n_no_iso}} languages have no ISO 639-3 code of their own, and {{n_lost}} rows of LinguaMeta found no place in Glottolog.

{{checks}}
