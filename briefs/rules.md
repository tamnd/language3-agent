# Rules for everybody who works on Language 3.0

These rules are for a person and for a program that does the work of a person. A program that works alone needs them most, because nobody looks at each step.

## What is true

- Say only what you know. Do not write that a native speaker or a teacher read a text when nobody did.
- Do not invent a source, a quote, a review or a number. When you do not find a source, say it.
- Open each source that you name. A title from your memory is not a source.

## Text

- Write plain English with short sentences and the active voice, as in `CONTRIBUTING.md` of each repository.
- Use no em dash and no en dash as punctuation, no emoji and no advertising. Cut a sentence that says nothing.
- One paragraph is one line. `scripts/style.py` finds a line break in a paragraph.
- Do not write `@name` in an issue or in a pull request, because GitHub sends a message to the person with this name.

## Repositories

- Work in your own worktree and on your own branch: `git worktree add ../language3-handbook-TOPIC -b BRANCH origin/main`.
- Do not change or delete what you did not make. Do not use `git stash`, because all worktrees of a clone share it.
- Add only your files to a commit. Say in plain English what the commit does.
- Do not push and do not open a pull request when your task does not say so.
- Run `scripts/ci.sh` before you say that the work is complete.

## Computers and services

- Run builds, tests and models on the computer that your task names, in your own folder. Look at the load and at the free space first. `tools/preview/remote.py` runs a command there.
- Do not open files with passwords or keys, do not make an account, and do not use a paid service.
- Send no name, no email address and no name of a project to an outside service. This is also a rule for the `User-Agent`: use a general one, as `image-fetch/1.0`.
- A file from the network can be dangerous. Put it into a new empty folder, keep your scripts in another folder, and start Python with `-I`.

## The report

The last message of a program is its report: what is done, with the paths, what failed, and what is not certain. Keep it below 500 words. A program does not start other programs of its kind when its task does not say so.
