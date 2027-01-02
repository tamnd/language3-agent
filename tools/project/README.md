# The tools for issues, pull requests and releases

The file [plan.toml](plan.toml) has the labels, the milestones and the issues of Language 3.0. The scripts bring GitHub to the state of this file, and they report what is done.

You need Python 3.12 or later, `git`, and the program [gh](https://cli.github.com) with an account that can write to the repositories. Give these scripts to no person and no workflow that must not change the project.

| Script | What it does |
| --- | --- |
| `issues.py` | Makes and changes labels, milestones and issues, ticks boxes, and closes issues with a report |
| `pr.py` | Opens a pull request with the reference to its issue, and waits until pull requests are merged |
| `update_branch.py` | Merges the newest main into a branch and solves the conflicts that have a clear answer |
| `wave_issues.py` | Writes the issues of new languages for `plan.toml` from their language plans |
| `series_issues.py` | Writes the issues of the vocabulary and grammar books for `plan.toml` from the plans of these books |
| `release.py` | Makes a release: the change notes, the pull request, the tag and the files |
| `regular.py` | Makes a patch release of the handbook at a fixed time, when main has something new |
| `progress.py` | Compares two releases of the handbook, ticks the boxes of the language issues and lists the new units |
| `unit_text.py` | Writes the text of the pull request for one unit of a course |

**Each command that changes GitHub is a dry run first.** It shows the requests with all their texts. Read them, and then run the same command with `--go`.

A key names an issue of the plan: the version of the milestone, the sign `|` and the title, as `v0.3.0|Build the lesson player`. Put it between quotation marks. The scripts find the number of the issue on GitHub, so there is no list of numbers that can become old.

## Issues

```sh
python3 tools/project/issues.py check        # finds faults in the plan, with no network
python3 tools/project/issues.py table        # prints the plan as Markdown, with no network
python3 tools/project/issues.py labels       # labels that are missing or different
python3 tools/project/issues.py sync         # milestones and issues that are missing
```

`sync` prints nothing when GitHub has the state of the plan. You can stop it and run it again at any time.

To change the plan, edit `plan.toml` in a pull request. After the merge, give `sync` the plan before the change. Then it also changes titles, texts, labels and milestones, and the issues keep their numbers:

```sh
git show HEAD^:tools/project/plan.toml >old.toml
python3 tools/project/issues.py sync --old old.toml
```

A box that is ticked stays ticked when its text does not change. A label that a person added stays. An issue with a new title takes the place of an old one in the same milestone and the same repository, in the order of the file. Look at the lines with `->` in the dry run before you use `--go`. When an issue goes out of the plan, `sync` says so and does not close it.

When a part of an issue is complete, tick its boxes. Write the first words of each box:

```sh
python3 tools/project/issues.py tick "v0.3.0|Add exercises for a new script" "Kana, pinyin" --say "The exercises for kana, pinyin and characters are in the app."
```

When an issue is complete, `done` ticks all boxes, closes the issue, ticks its line in the tracking issue and writes a comment there. It stops when the pull request is not merged. With only a version as the key, it writes only the comment.

```sh
python3 tools/project/issues.py done "v0.3.0|Build the lesson player" --pull https://github.com/OWNER/NAME/pull/12 --say "A learner can now do a unit from the start to the end."
```

For new languages, `wave_issues.py` prints one issue for each language plan. Each plan has the table `## Levels` and the list `## Checklist`. Read the text and add it to `plan.toml`.

```sh
python3 tools/project/wave_issues.py ../plans/languages ko=Korean es=Spanish >issues.toml
```

## Pull requests

GitHub joins all commits of a pull request into one commit. A branch that started from the merged branch then has conflicts with its own old text. Before you open the next pull request, bring the branch up to date:

```sh
python3 tools/project/update_branch.py ../language3-handbook
```

The script keeps the file of the branch only when the file of main is in the history of the branch. It removes change notes that are in a release, and it takes the table of the books in the README from main. Only `release.py` writes that table, with `scripts/books_table.py` of the handbook, because the links go to the latest release. When a conflict has no clear answer, it names the file and makes no commit. It pushes nothing.

Commit your work on a branch, and write the text of the pull request into a file outside of the repository. The text has the parts `## Changes`, `## Checks` and `## Not checked`. The script adds the first line with the references.

```sh
python3 tools/project/pr.py open "v0.3.0|Build the lesson player" --dir ../language3-app --title "Add the lesson player" --label kind/app --label lang/all --body text.md
python3 tools/project/pr.py wait https://github.com/OWNER/NAME/pull/12
```

The issue closes at the merge. Use `--part` when it must stay open, and only the version as the key when the change has no issue. `open` turns on the automatic merge, so GitHub merges the pull request when the check `ci` passes. `wait` listens to events and ends with the status 0 only when all pull requests are merged.

## Releases

```sh
python3 tools/project/release.py v0.1.4 --milestone v0.2.0 --dir ../language3-app
```

The new version must be the next patch, minor or major version after the last tag. With `--go`, the script joins the change notes, writes the version into the files, opens the pull request, waits for the merge, sets a signed tag and waits for the workflow `release.yml`. You need a key for signed tags in Git. When a run stops after the merge, the same command goes on with the tag.

### Releases at a fixed time

```sh
python3 tools/project/regular.py --milestone v0.2.0 --dir ../language3-handbook-release --books ~/books --hours 3
```

With `--go`, the script looks at main of the handbook every three hours. When there is a new change note, it makes the next patch release, brings the new books to the folder `~/books`, starts the refresh of the site, and runs `progress.py`. It removes no file from the folder, and it names the files that are not in the release. `--dir` must be a clean worktree that no person uses. After a fault the script stops, because a person must look. Without `--hours` it does one round.

### The issues of the languages after a release

```sh
python3 tools/project/progress.py v0.1.14 v0.1.15 --dir ../language3-handbook
```

The script reads only the names of the files in the two releases. A box as "B1 for English speakers, 36 units in 2 books" or "The plan of the story and the words of C1" gets a tick when the release has all these units or the plan. Each issue gets one comment with the new units. Boxes about sound, voices and readers are for a person. Run it only once for each pair of releases, because each run writes the comments again.

## The text for a unit

```sh
uv run python tools/project/unit_text.py ko a1-u04 --courses ../language3-courses --unsure "We found no source for the word for cold noodles." >text.md
```

The script counts the parts of the unit, checks the course, and says which texts are missing and which ones no person has read. For more units, make one pull request for each, and wait for the merge before you open the next one.
