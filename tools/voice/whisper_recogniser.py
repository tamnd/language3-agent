#!/usr/bin/env python3
"""A recogniser for `lhb voice`: it hears the clips with faster-whisper on the processor. It downloads no model."""

import argparse
import json
import pathlib
import sys


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("model", type=pathlib.Path, help="the folder of a model for faster-whisper")
    ap.add_argument("--name", required=True, help="the model and its version, for the records")
    ap.add_argument("--threads", type=int, default=4, help="(4)")
    a = ap.parse_args(argv)
    if not a.model.is_dir():
        ap.error(f"{a.model} is not a folder")
    from faster_whisper import WhisperModel

    model = WhisperModel(str(a.model), device="cpu", compute_type="int8", cpu_threads=a.threads)
    for row in sys.stdin:
        r = json.loads(row)
        parts, _ = model.transcribe(r["file"], language=r["lang"], beam_size=5, condition_on_previous_text=False)
        text = " ".join(p.text.strip() for p in parts)
        print(json.dumps({"file": r["file"], "text": text, "engine": a.name}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
