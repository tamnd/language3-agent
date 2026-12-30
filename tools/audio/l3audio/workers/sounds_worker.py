"""Write the sounds that a clip has, in IPA, with a model that knows no words. Runs in venv/speech.

Reads one JSON object for each line: {"clip"}. Prints {"ok", "phones", "at"}. Whisper knows no Esperanto and no Sindarin, and
it writes Latin badly. This model hears only the sounds one after the other, so it can judge these languages too.
"""

import json
import os
import pathlib
import sys

import numpy as np
import soundfile
import soxr
import torch

torch.set_num_threads(int(os.environ.get("L3_THREADS", "3")))
MODEL = "facebook/wav2vec2-xlsr-53-espeak-cv-ft"


def load():
    from huggingface_hub import hf_hub_download
    from transformers import Wav2Vec2ForCTC

    names = json.loads(pathlib.Path(hf_hub_download(MODEL, "vocab.json")).read_text())
    return Wav2Vec2ForCTC.from_pretrained(MODEL).eval(), {v: k for k, v in names.items()}


def hear(model, names, path):
    x, rate = soundfile.read(path)
    x = soxr.resample(np.asarray(x), rate, 16000)
    x = (x - x.mean()) / (x.std() + 1e-7)
    with torch.no_grad():
        best = model(torch.tensor(x, dtype=torch.float32)[None]).logits[0].argmax(-1).tolist()
    step = len(x) / 16000 / max(len(best), 1)
    out = [(names[i], round(k * step, 3)) for k, i in enumerate(best) if k == 0 or i != best[k - 1]]
    out = [p for p in out if not p[0].startswith("<")]
    return dict(phones=" ".join(p for p, _ in out), at=[t for _, t in out])  # `at`: where each sound starts, seconds


def main():
    keep, sys.stdout = sys.stdout, sys.stderr
    model = None
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            model = model or load()
            answer = dict(ok=True, **hear(*model, json.loads(line)["clip"]))
        except Exception as e:  # one bad clip must not stop a long run
            answer = dict(ok=False, error=f"{type(e).__name__}: {e}")
        print(json.dumps(answer, ensure_ascii=False), file=keep, flush=True)


if __name__ == "__main__":
    main()
