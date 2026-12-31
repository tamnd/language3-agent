"""Speak Vietnamese with VieNeu-TTS v3 Turbo. Same protocol as kokoro_worker.py. Runs in venv/main."""

import json
import os
import sys

import numpy as np
import soundfile

os.environ.setdefault("OMP_NUM_THREADS", os.environ.get("L3_THREADS", "3"))


def main():
    keep, sys.stdout = sys.stdout, sys.stderr
    from vieneu import Vieneu

    v = Vieneu()
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            job = json.loads(line)
            np.random.seed(int(job.get("take") or 0) + 1)
            more = {"phoneme_dict": job["ipa"]} if isinstance(job.get("ipa"), dict) else {}
            audio = np.asarray(v.infer(job.get("reading") or job["text"], voice=job["voice"], **more))
            soundfile.write(job["out"], audio, v.sample_rate, subtype="FLOAT")
            answer = dict(ok=True, rate=v.sample_rate, seconds=round(len(audio) / v.sample_rate, 3))
        except Exception as e:
            answer = dict(ok=False, error=f"{type(e).__name__}: {e}")
        print(json.dumps(answer, ensure_ascii=False), file=keep, flush=True)


if __name__ == "__main__":
    main()
