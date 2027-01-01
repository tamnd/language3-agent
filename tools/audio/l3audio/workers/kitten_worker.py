"""Speak with Kitten TTS 2 Mini. Runs in venv/speech and needs only onnxruntime, numpy and the text part of Kokoro.

Reads and writes the same JSON lines as kokoro_worker.py. The package kittenml wants many parts that this model does not
use, so this is a small program of its own. It gives the model the same symbols as the package does.
"""

import json
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import numpy as np
import soundfile
from l3audio import spelling

REPO = "KittenML/kitten-tts-2-mini"
RATE = 24000
END = 10  # the symbol after the last sound


class Model:
    def __init__(self):
        import onnxruntime
        from huggingface_hub import hf_hub_download

        self.get = lambda name: hf_hub_download(REPO, name)
        self.vocab = json.loads(pathlib.Path(self.get("vocab.json")).read_text())
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = int(os.environ.get("L3_THREADS", "3"))
        self.net = onnxruntime.InferenceSession(self.get("kitten_tts_2_mini.onnx"), options)
        self.packs, self.japanese = {}, None

    def pack(self, language, voice):
        """A voice, or a mixture as seoyeon:0.6+ja/yuki:0.4, where ja/yuki is a voice of another language."""
        total, weight = 0, 0
        for part in voice.split("+"):
            name, _, w = part.partition(":")
            home, _, name = name.rpartition("/")
            home, w = home or language, float(w or 1)
            if home not in self.packs:
                with np.load(self.get(f"voices_{home}.npz")) as z:
                    self.packs[home] = {k: z[k].astype(np.float32) for k in z.files}
            total, weight = total + w * self.packs[home][name], weight + w
        return total / weight

    def sounds(self, text, language):
        if language != "ja":
            return spelling.sounds(text, language)
        if self.japanese is None:
            from misaki import ja

            self.japanese = ja.JAG2P()
        return "".join(
            c for c in spelling.fold(self.japanese(text)[0]) if not (c == "-" or c.isdigit() or "A" <= c <= "Z")
        )


M = None


def speak(job):
    global M
    M = M or Model()
    language = job["language"]
    text = job["text"] if language == "ja" else job.get("reading") or job["text"]
    shown = job.get("ipa") or M.sounds(text, language)
    ids = [M.vocab["," if c in "()" else c] for c in shown if c in M.vocab or c in "()"]
    tokens = [0, *ids, END, 0]
    if len(tokens) > 510:
        raise ValueError(f"the line is too long: {len(ids)} sounds")
    pack = M.pack(language, job["voice"])
    row = min(len(tokens) - 1 + [0, 12, 30, 60][int(job.get("take") or 0) % 4], len(pack) - 1)
    audio, count = M.net.run(
        None,
        {
            "input_ids": np.array([tokens], dtype=np.int64),
            "style": pack[row][None],
            "speed": np.array([float(job.get("speed") or 1)], dtype=np.float32),
        },
    )
    audio = np.clip(np.ravel(audio), -1, 1).astype(np.float32)
    count = np.ravel(count)
    step = max(1, round(len(audio) / max(int(count.sum()), 1)))
    tail = max(0, int(count[-1]) - 1) * step  # the model can make a noise after the end
    audio = audio[: len(audio) - tail].copy()
    n = min(120, len(audio) // 8)
    audio[:n] *= np.linspace(0, 1, n, dtype=np.float32)
    audio[len(audio) - n :] *= np.linspace(1, 0, n, dtype=np.float32)
    soundfile.write(job["out"], audio, RATE, subtype="FLOAT")
    return dict(ok=True, phones=shown, rate=RATE, seconds=round(len(audio) / RATE, 3))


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
