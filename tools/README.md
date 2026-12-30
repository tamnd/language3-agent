# Tools for the people who make Language 3.0

The program `lhb` works on course data, and it is for everybody. The scripts in this folder are for the work on the project itself. They are not in the wheel of `lhb`. Each folder has its own README with the commands.

Rules for a script in this folder:

- It works for each person and on each computer. The code has no path, no name of a computer and no name of a person. Use an option, an environment variable or a file with an example.
- It has no secret in it. For GitHub it uses the program `gh`, which has your account.
- A script that changes something on GitHub shows first what it would do. It acts only with the option `--go`.
- It uses the standard library of Python 3.12 where this is possible.
- The parts that need no network have a test in `tests/`.

| Folder | What it is for |
| --- | --- |
| `project/` | Issues, pull requests and releases |
| `preview/` | Look at a book before the pull request |
| `pictures/` | The faces of the people and the icons for words |
| `checks/` | Small checks of a lesson, a font and a topic |
| `voice/` | Engines and recognisers for `lhb voice` |
| `catalogue/` | Tables of all languages of the world, and the plan of the waves |
| `audio/` | The sound of the lessons: clips, learner speed, tracks and checks, with free voices only |
