"""One archive for each book, and the table that names the archives.

NAME-<first 12 signs of its SHA-256>.tar.gz has the folder NAME with the tracks NN-NN.m4a, their slow and repeat
versions, a JSON file for each of them, and index.json. This is the form that docs/audio.md of the handbook describes.
The same sound gives the same archive, byte for byte, because the times and the owners of the files are not in it.
"""

import gzip
import hashlib
import io
import json
import pathlib
import re
import tarfile
import tomllib


def voiced(track):
    """The lines that a voice can say. A person who says only "..." says nothing."""
    return [x for x in track["lines"] if re.search(r"\w", x["text"])]


def text_hash(text):
    return hashlib.sha256(text.encode()).hexdigest()


def sound_list(folder):
    """What index.json says: for each track its lines with the voice and the hash of the text."""
    voices, tracks = {}, {}
    for p in sorted(folder.glob("*.json")):
        if not re.fullmatch(r"\d\d-\d\d\.json", p.name):
            continue
        r = json.loads(p.read_text())
        lines = []
        for c in r["cues"]:
            s = r["speakers"][c["speaker"]]
            name = s["voice"]["id"]
            voices[name] = dict(
                name=s["voice"]["name"],
                engine=s["engine"]["name"],
                version=s["engine"]["version"],
                source=s["engine"]["source"],
                licence=s["licence"],
                credit=s["credit"],
            )
            lines.append(
                dict(speaker=c["speaker"], voice=name, start=c["start"], end=c["end"], text_sha256=text_hash(c["text"]))
            )
        tracks[p.stem] = dict(seconds=r["seconds"], sha256=r["sha256"]["m4a"], lines=lines)
    return dict(
        book=folder.name,
        kind="synthetic",
        licence="CC-BY-SA-4.0",
        note="A program made these voices and checked them. No person has listened to them for this record.",
        voices=dict(sorted(voices.items())),
        tracks=tracks,
    )


def archive(folder):
    """The bytes of the archive of one book."""
    listed = sound_list(folder)
    files = {}
    for t in listed["tracks"]:
        for p in [folder / f"{t}{kind}.{end}" for kind in ("", ".slow", ".repeat") for end in ("m4a", "json")]:
            if p.exists():
                files[f"{folder.name}/{p.name}"] = p.read_bytes()
    files[f"{folder.name}/index.json"] = (json.dumps(listed, ensure_ascii=False, indent=1) + "\n").encode()
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.USTAR_FORMAT) as t:
        for name, data in sorted(files.items()):
            entry = tarfile.TarInfo(name)
            entry.size, entry.mode = len(data), 0o644
            t.addfile(entry, io.BytesIO(data))
    done = io.BytesIO()
    with gzip.GzipFile(filename="", fileobj=done, mode="wb", mtime=0) as g:
        g.write(raw.getvalue())
    return done.getvalue(), listed


def table(books):
    head = "# The sound of the books. Each file is in the release with the tag `audio`. A program writes this table.\n"
    rows = []
    for name, b in sorted(books.items()):
        rows.append(f'\n[{name}]\nfile = "{b["file"]}"\nsha256 = "{b["sha256"]}"\n')
    return head + "".join(rows)


def pack(book, audio, out):
    """Write the archive of a book to `out`, and its row in out/audio.toml. Every track of the book must be there."""
    book = json.loads(pathlib.Path(book).read_text()) if not isinstance(book, dict) else book
    folder, out = pathlib.Path(audio) / book["name"], pathlib.Path(out)
    missing = [t["id"] for t in book["tracks"] if not (folder / f"{t['id']}.m4a").exists()]
    if missing:
        raise SystemExit(f"{book['name']} is not complete: no sound for {', '.join(missing)}")
    for t in book["tracks"]:
        for kind in ("", ".slow", ".repeat"):
            p = folder / f"{t['id']}{kind}.json"
            if not kind or p.exists():
                cues = json.loads(p.read_text())["cues"]
                if [x["text"] for x in voiced(t)] != [c["text"] for c in cues]:
                    raise SystemExit(f"{book['name']} {t['id']}{kind} has another text now: run `tracks` again")
    data, listed = archive(folder)
    extra = sorted(set(listed["tracks"]) - {t["id"] for t in book["tracks"]})
    if extra:
        raise SystemExit(f"{book['name']} has old tracks that the book does not have: {', '.join(extra)}")
    full = hashlib.sha256(data).hexdigest()
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob(f"{book['name']}-{'[0-9a-f]' * 12}.tar.gz"):
        old.unlink()
    name = f"{book['name']}-{full[:12]}.tar.gz"
    (out / name).write_bytes(data)
    toml = out / "audio.toml"
    books = tomllib.loads(toml.read_text()) if toml.exists() else {}
    seconds = round(sum(t["seconds"] for t in listed["tracks"].values()))
    books[book["name"]] = dict(file=name, sha256=full)
    toml.write_text(table(books))
    return name, len(data), seconds
