#!/usr/bin/env python3
"""An engine for `lhb voice`: it makes the clips with a voice of Piper. It needs the package piper-tts."""

import argparse
import json
import sys
import wave


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("model", help="the file VOICE.onnx, with VOICE.onnx.json next to it")
    a = ap.parse_args(argv)
    from piper import PiperVoice

    voice = PiperVoice.load(a.model)
    for row in sys.stdin:
        r = json.loads(row)
        with wave.open(r["out"], "wb") as w:
            voice.synthesize_wav(r["text"], w)


if __name__ == "__main__":
    main()
