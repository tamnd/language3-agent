#!/usr/bin/env python3
"""Download clips of real people with their texts, to test a recogniser. Do not put them into a course.

The sentences are from FLEURS (CC BY 4.0), and the words from Lingua Libre on Wikimedia Commons, each with its own
licence. Run the script with `python3 -I`.
"""

import argparse
import json
import pathlib
import re
import sys
import tarfile
import time
import urllib.error
import urllib.parse
import urllib.request

AGENT = {"User-Agent": "clip-fetch/1.0"}
FLEURS = "https://huggingface.co/datasets/google/fleurs/resolve/70bb2e84b976b7e960aa89f1c648e09c59f894dd/data/"
COMMONS = "https://commons.wikimedia.org/w/api.php?"
# Our code: the folder in FLEURS (it has no Latin and no Esperanto), and the code in Lingua Libre.
LANGUAGES = {"vi": ("vi_vn", "vie"), "en": ("en_us", "eng"), "zh": ("cmn_hans_cn", "cmn"), "ja": ("ja_jp", "jpn"),
             "eo": (None, "epo"), "la": (None, "lat")}
LARGEST = 5_000_000         # bytes of one clip
PAUSE, LONGEST_WAIT = 5, 600    # seconds: between two words, and for a server that has too much to do
TITLE = re.compile(r"File:LL-Q\d+ \(\w+\)-(.+)\.wav")


class Busy(ValueError):
    """The server wants no more requests now."""


def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=120)


def patient(url):
    """Wait one time when the server says that there are too many requests, as long as it asks."""
    for last in (False, True):
        try:
            return get(url)
        except urllib.error.HTTPError as e:
            if e.code != 429:
                raise
            wait = e.headers.get("Retry-After") or ""
            wait = max(60, int(wait)) if wait.isdecimal() else 60
            if last or wait > LONGEST_WAIT:
                raise Busy(f"the server wants no more requests now. Try again later than in {wait} s") from None
            time.sleep(wait)


def read(url, most):
    with patient(url) as r:
        data = r.read(most + 1)
    if len(data) > most:
        raise ValueError(f"{url} has more than {most} bytes")
    return data


def spread(items, count):
    """`count` items from the whole list, and not only the first ones."""
    return items[::max(1, len(items) // count)][:count] if count else []


def word(title):
    """The word of a file of Lingua Libre: `File:LL-Q9199 (vie)-Speaker-nước.wav`. A name can have `-` too."""
    m = TITLE.fullmatch(title)
    speaker, _, text = m[1].partition("-") if m else ("", "", "")
    return text.strip() if speaker else ""


def sentences(folder, name, count):
    """The first sentences of the test part of FLEURS. The archive is a stream, so it stops after the last clip."""
    base = f"{FLEURS}{name}/"
    text = {}
    for row in read(base + "dev.tsv", 20_000_000).decode().splitlines():
        cells = row.split("\t")
        text[cells[1]] = cells[2]
    done = 0
    with patient(base + "audio/dev.tar.gz") as r, tarfile.open(fileobj=r, mode="r|gz") as archive:
        for m in archive:
            if done == count:
                break
            clip = pathlib.PurePosixPath(m.name).name
            if m.isfile() and clip in text and m.size <= LARGEST:
                # The name of the new file is a number, so the archive cannot choose a path.
                path = folder / f"sentence-{done:03}.wav"
                path.write_bytes(archive.extractfile(m).read())
                yield {"file": str(path), "kind": "sentence", "text": text[clip], "licence": "CC BY 4.0",
                       "source": f"{base}audio/dev.tar.gz#{clip}"}
                done += 1


def words(folder, code, count):
    ask = {"action": "query", "generator": "categorymembers", "gcmtype": "file", "gcmlimit": 500, "format": "json",
           "gcmtitle": f"Category:Lingua Libre pronunciation-{code}", "prop": "imageinfo",
           "iiprop": "url|size|extmetadata", "iiextmetadatafilter": "LicenseShortName|Artist"}
    found = json.loads(read(COMMONS + urllib.parse.urlencode(ask), 20_000_000)).get("query", {}).get("pages", {})
    pages = [p for p in sorted(found.values(), key=lambda p: p["title"])
             if word(p["title"]) and p.get("imageinfo") and p["imageinfo"][0]["size"] <= LARGEST]
    for i, p in enumerate(spread(pages, count)):
        info = p["imageinfo"][0]
        path = folder / f"word-{i:03}.wav"
        path.write_bytes(read(info["url"], LARGEST))
        about = {k: re.sub(r"<[^>]*>", "", v["value"]).strip() for k, v in info.get("extmetadata", {}).items()}
        yield {"file": str(path), "kind": "word", "text": word(p["title"]), "licence": about.get("LicenseShortName"),
               "by": about.get("Artist"), "source": info.get("descriptionurl", info["url"])}
        time.sleep(PAUSE)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("out", type=pathlib.Path, help="a new folder")
    ap.add_argument("--language", action="append", choices=LANGUAGES, help="you can give it again (all)")
    ap.add_argument("--count", type=int, default=20, help="sentences, and also words, of each language (20)")
    a = ap.parse_args(argv)
    if a.count < 1:
        ap.error("--count must be 1 or more")
    if a.out.exists():
        ap.error(f"{a.out} is there already: give a new folder")
    a.out.mkdir(parents=True)
    status, busy = 0, set()
    with (a.out / "clips.jsonl").open("w", encoding="utf-8") as notes:
        for lang in dict.fromkeys(a.language or LANGUAGES):
            folder = a.out / lang
            folder.mkdir()
            for make, code in zip((sentences, words), LANGUAGES[lang], strict=True):
                done = 0
                if not code or make in busy:
                    continue
                try:
                    for row in make(folder, code, a.count):
                        notes.write(json.dumps({"lang": lang, **row}, ensure_ascii=False) + "\n")
                        done += 1
                except (OSError, ValueError, tarfile.TarError) as e:
                    print(f"{lang}: {make.__name__}: {e}", file=sys.stderr)
                    status = 1
                    if isinstance(e, Busy):
                        busy.add(make)      # do not ask the same server for the next language
                print(f"{lang}: {done} {make.__name__}")
    return status


if __name__ == "__main__":
    sys.exit(main())
