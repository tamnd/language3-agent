"""Speak with Qwen3-TTS 0.6B CustomVoice. Runs in venv/qwen and reads the same JSON lines as kitten_worker.py.

The model says a line in a new way each time, so the number of the take is the seed: the same job gives the same sound.
It has no control of the speed.
"""

import json
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import numpy as np
import soundfile
from l3audio import spelling

REPO = "Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice"
NAMES = {"ko": "Korean", "zh": "Chinese", "en": "English", "ja": "Japanese", "de": "German", "fr": "French"}
NAMES |= {"pt": "Portuguese", "es": "Spanish", "it": "Italian"}
FRAMES = 12.5  # frames of sound in a second
M = None


def speak(job):
    global M
    import torch

    if M is None:
        from huggingface_hub import snapshot_download
        from qwen_tts import Qwen3TTSModel

        torch.set_num_threads(int(os.environ.get("L3_THREADS", "3")))
        M = Qwen3TTSModel.from_pretrained(snapshot_download(REPO), device_map="cpu", dtype=torch.float32)
    text = job.get("reading") or job["text"]
    text = spelling.tidy(text) if job["language"] in spelling.VOICE else text
    torch.manual_seed(1000 + int(job.get("take") or 0))
    most = int(FRAMES * (3 + 0.5 * len(text)))  # a line that does not end is a mistake of the model
    with torch.inference_mode():
        sounds, rate = M.generate_custom_voice(
            text=text, language=NAMES[job["language"]], speaker=job["voice"], max_new_tokens=most
        )
    audio = np.clip(np.ravel(sounds[0]), -1, 1).astype(np.float32)
    n = min(120, len(audio) // 8)
    audio[:n] *= np.linspace(0, 1, n, dtype=np.float32)
    audio[len(audio) - n :] *= np.linspace(1, 0, n, dtype=np.float32)
    soundfile.write(job["out"], audio, rate, subtype="FLOAT")
    return dict(ok=True, phones=text, rate=rate, seconds=round(len(audio) / rate, 3))


def main():
    keep, sys.stdout = sys.stdout, sys.stderr
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            answer = speak(json.loads(line))
        except Exception as e:  # one bad line must not stop a long run
            answer = dict(ok=False, error=f"{type(e).__name__}: {e}")
        print(json.dumps(answer, ensure_ascii=False), file=keep, flush=True)


if __name__ == "__main__":
    main()
