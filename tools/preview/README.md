# The tools to look at a book before the pull request

The press of [language3-handbook](https://github.com/tamnd/language3-handbook) makes a PDF and an EPUB from the lessons. These scripts do this for a worktree as it is now, also with no commit, and they show you the pages. The work can run on another computer, so that your own one stays fast.

| Script | What it does |
| --- | --- |
| `preview.py book` | Checks one book, makes it, fetches the files, and puts all pages on one sheet |
| `preview.py pair` | Puts two pages of a PDF side by side in a large size |
| `remote.py` | Runs a command of a repository on the host, with the files of your worktree |

## The host

With no host, all work runs on your computer, in the folder `.cache/language3` of your home folder. To use another computer, set these variables. The names are examples.

```sh
export LANGUAGE3_HOST=me@build.example      # a name that `ssh` accepts with no question for a password
export LANGUAGE3_HOST_FOLDER=language3      # the folder for the work, below the home folder there
export LANGUAGE3_HOST_PATH=.local/bin       # where `uv` is, when it is not in PATH there
```

When more than one person or program works on one host with the same folder, let the heavy commands wait for each other. This number is how many can run at the same time. A command waits at most 15 minutes for a free place, and the host needs `flock` for it.

```sh
export LANGUAGE3_HOST_JOBS=3
```

The host needs `bash`, `git`, `rsync`, [uv](https://docs.astral.sh/uv/), Java for EPUBCheck, and `pdftoppm` and `pdfinfo` from Poppler. Your computer needs Python 3.12, `ssh`, `rsync` and `ffmpeg`, and `pdftoppm` for `pair`. The scripts write only into the folders `preview` and `work` in the folder of the host, and into `places` for the waiting. They remove files there that your worktree does not have, so keep nothing of your own in these two folders.

## One book

```sh
python3 tools/preview/preview.py book ../language3-handbook books/vi/en/a1
```

The last lines are the sheet with all pages and the PDF. The checks are those of the handbook: the form of each block, the level, and the method. A line with `look:` is only a hint. The first run takes longer, because the host gets the fonts and EPUBCheck. Make the first book alone, and the next ones at the same time if you like. The status is 1 when a check found a fault, also when the book was made.

- `--pages 4-9 --dpi 110` gives single pages that you can read, in the folder `pages` beside the PDF.
- `--last 16` gives the last 16 pages, for the unit that you wrote now.
- `--no-epub` makes only the PDF.
- `--press ../other-worktree` takes the design, the scripts and all other files from another worktree, and only the books of the same target language and the pictures from the first one. So a writer sees the lessons in a new design before it is merged. Add `--name` to keep both books.
- `--pictures FOLDER` adds pictures that are not in the repository yet.

```sh
python3 tools/preview/preview.py pair /tmp/language3-preview/vi-from-en-a1/vi-from-en-a1.pdf 6 7
```

## The checks and all books

```sh
python3 tools/preview/remote.py ../language3-handbook scripts/ci.sh
python3 tools/preview/remote.py ../language3-handbook "ALL=1 scripts/build.sh && scripts/epubcheck.sh" --fetch dist
python3 tools/preview/remote.py ../language3-agent 'CHANGES_BASE=$(git rev-parse origin/main) scripts/ci.sh'
```

`remote.py` works for each repository. The host makes a clone from `origin`, takes the newest `main`, and puts the files of your worktree over it. `--fetch` copies a folder back when the command had no error. The same worktree uses the same folder on the host, so do not run two commands of one worktree at the same time, or give the second one a `--name`.

To see that a change of one lesson makes only the books of this lesson, build two times and change a lesson between them:

```sh
python3 tools/preview/remote.py ../language3-handbook "scripts/build.sh && echo 'One more line.' >>books/vi/en/a1/01.md && scripts/build.sh"
```
