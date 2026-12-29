"""Read the course files of a folder."""

import csv
import json
import pathlib
import re

import yaml

Loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
BUNDLED = pathlib.Path(__file__).parent / "schema"


class _Unique(Loader):
    """A loader that refuses the same key two times. Only `true` and `false` are not text: `no` is a word and a code."""

    yaml_implicit_resolvers = {
        first: [x for x in rules if x[0] != "tag:yaml.org,2002:bool"]
        for first, rules in Loader.yaml_implicit_resolvers.items()
    }


def _mapping(loader, node, deep=False):
    keys = set()
    for key, _ in node.value:
        name = loader.construct_object(key, deep=True)
        if name in keys:
            raise yaml.constructor.ConstructorError(None, None, f"the key `{name}` is there two times", key.start_mark)
        keys.add(name)
    return Loader.construct_mapping(loader, node, deep)


_Unique.add_implicit_resolver("tag:yaml.org,2002:bool", re.compile("^(true|false)$"), list("tf"))
_Unique.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _mapping)


def load(path):
    return yaml.load(path.read_text(encoding="utf-8"), _Unique)


def find_root(start):
    """The nearest folder upwards that has a folder `languages`, or the start itself."""
    start = pathlib.Path(start).resolve()
    for folder in (start, *start.parents):
        if (folder / "languages").is_dir():
            return folder
    return start


class File:
    """One course file: its path, its kind, its data and its text."""

    def __init__(self, root, path, kind):
        self.path, self.kind = path, kind
        self.where = path.relative_to(root).as_posix()
        self.text = path.read_text(encoding="utf-8")
        self.data, self.error = None, None
        try:
            self.data = yaml.load(self.text, _Unique)
        except yaml.YAMLError as e:
            self.error = " ".join(str(e).split())

    def line(self, record):
        """The number of the first line that has the id."""
        for i, text in enumerate(self.text.splitlines(), 1):
            if record and record in text:
                return i
        return 1


class Courses:
    """All files of a folder: the core, the languages and the extra texts of pairs."""

    def __init__(self, root):
        self.root = pathlib.Path(root)
        folder = self.root / "schema"
        folder = folder if folder.is_dir() else BUNDLED
        self.schemas = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.json"))}
        self.points = self._one("core/points.yaml", "points")
        self.topics = {p.stem: File(self.root, p, "topic") for p in sorted((self.root / "core/topics").glob("*.yaml"))}
        self.languages = {p.name: self._language(p) for p in self._folders("languages")}
        self.pairs = {p.name: self._pair(p) for p in self._folders("pairs")}
        self.shared = self._one("shared/answers.yaml", "answers")
        self.retired = {}
        gone = self.root / "retired.csv"
        if gone.exists():
            with gone.open(encoding="utf-8", newline="") as f:
                self.retired = {row["id"]: row.get("reason") or "" for row in csv.DictReader(f)}

    def _one(self, path, kind):
        return File(self.root, self.root / path, kind) if (self.root / path).exists() else None

    def _folders(self, name):
        folder = self.root / name
        return sorted(p for p in folder.iterdir() if p.is_dir()) if folder.is_dir() else []

    def _files(self, folder, kinds, unit):
        files = {k: File(self.root, folder / f"{k}.yaml", k) for k in kinds if (folder / f"{k}.yaml").exists()}
        units = {p.stem: File(self.root, p, unit) for p in sorted((folder / "units").glob("*.yaml"))}
        return {"files": files, "units": units}

    def _language(self, folder):
        part = self._files(folder, ("language", "sounds", "plan"), "unit")
        texts = {k: folder / f"texts/{k}.yaml" for k in ("course", "points")}
        part["texts"] = {k: File(self.root, p, f"texts-{k}") for k, p in texts.items() if p.exists()}
        topics = sorted((folder / "texts/topics").glob("*.yaml"))
        part["topics"] = {p.stem: File(self.root, p, "texts-topic") for p in topics}
        return part

    def _pair(self, folder):
        return self._files(folder, ("course",), "pair-unit")

    @property
    def sets(self):
        return self.shared.data["sets"] if self.shared and self.shared.data else {}

    def sources(self):
        """The languages in which a learner can read: they have the folder `texts`."""
        return [code for code, part in self.languages.items() if part["texts"] or part["topics"]]

    def all_files(self):
        yield from (f for f in (self.points, self.shared) if f)
        yield from self.topics.values()
        for part in (*self.languages.values(), *self.pairs.values()):
            for group in ("files", "units", "texts", "topics"):
                yield from part.get(group, {}).values()
