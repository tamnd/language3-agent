"""Speak with Qwen3-TTS 0.6B CustomVoice. Runs in venv/qwen and reads the same JSON lines as kitten_worker.py.

The model says a line in a new way each time. It has no control of the speed. On a CPU it is slow for one line, so it
makes lines in batches: the job {"many": [jobs]} makes them ready, and then each job by itself gets its sound at once.

Another computer can do the slow part. `python qwen_worker.py JOBS.jsonl FOLDER` makes a WAV file of each job. Then the
tool runs with L3_QWEN_SHELF=FOLDER, takes the sounds from there, and does not load the model.
"""

import ctypes
import gc
import hashlib
import json
import os
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import numpy as np
import soundfile
from l3audio import spelling

REPO = "Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice"
NAMES = {"ko": "Korean", "zh": "Chinese", "en": "English", "ja": "Japanese", "de": "German", "fr": "French"}
NAMES |= {"pt": "Portuguese", "es": "Spanish", "it": "Italian"}
FRAMES = 12.5  # frames of sound in a second
AGAIN, KEEP, BATCH = (
    4,
    400,
    int(os.environ.get("L3_BATCH", "8")),
)  # takes in one batch for a difficult line, and sounds that stay in the memory
M, READY = None, {}


def words(job):
    """The text as the model gets it."""
    text = job["text"] if job["language"] == "zh" else job.get("reading") or job["text"]  # it does not know pinyin
    return spelling.tidy(text) if job["language"] in spelling.VOICE else text


def load():
    """The model in less than 2 GB of memory. The layers that write the sound have weights of 8 bits."""
    global M
    import torch
    from huggingface_hub import snapshot_download
    from qwen_tts import Qwen3TTSModel
    from safetensors import safe_open

    torch.set_num_threads(int(os.environ.get("L3_THREADS", "3")))
    torch.backends.quantized.engine = "x86"
    place = pathlib.Path(snapshot_download(REPO))
    M = Qwen3TTSModel.from_pretrained(str(place), device_map="cpu", dtype=torch.bfloat16)
    table = M.model.talker.model.text_embedding  # 600 MB, and a line needs some rows only, so it stays on the disk
    table.weight.data = safe_open(place / "model.safetensors", "pt").get_tensor("talker.model.text_embedding.weight")
    M.model.speech_tokenizer.model.encoder = None  # it is for the copy of a voice, and we never do this
    small(M.model.talker)
    M.model.speech_tokenizer.model.float()
    gc.collect()
    ctypes.CDLL("libc.so.6").malloc_trim(0)


def small(part):
    import torch
    from torch.ao.nn.quantized.dynamic import Linear
    from torch.ao.quantization import per_channel_dynamic_qconfig

    for name, x in list(part.named_children()):
        if isinstance(x, torch.nn.Embedding) and x.weight.numel() > 10**8:  # the table of all words: read, never added
            x.register_forward_hook(lambda m, a, y: y.float())
        elif (
            name in ("lm_head", "codec_head") or next(x.children(), None) is None and not isinstance(x, torch.nn.Linear)
        ):
            x.float()  # the last step decides where a word ends, so it stays exact
        elif isinstance(x, torch.nn.Linear):
            x.float().qconfig = per_channel_dynamic_qconfig
            setattr(part, name, Linear.from_float(x))
        else:
            small(x)
            for p in x.parameters(recurse=False):
                p.data = p.data.float()


def many(jobs):
    """Say some lines in one batch. Eight lines cost little more time than one line."""
    import torch

    if M is None:
        load()
    texts = [words(j) for j in jobs]
    torch.manual_seed(1000 + int(jobs[0].get("take") or 0))
    most = int(FRAMES * (3 + 0.5 * max(map(len, texts))))  # a line that does not end is a mistake of the model
    with torch.inference_mode():
        sounds, rate = M.generate_custom_voice(
            text=texts,
            language=[NAMES[j["language"]] for j in jobs],
            speaker=[j["voice"] for j in jobs],
            max_new_tokens=most,
        )
    while len(READY) > KEEP:
        READY.pop(next(iter(READY)))
    for job, text, x in zip(jobs, texts, sounds, strict=True):
        READY[place(job)] = text, np.ravel(x), rate


def place(job):
    return job["language"], job["voice"], words(job), int(job.get("take") or 0)


def shelf(folder, job):
    return pathlib.Path(folder) / (hashlib.sha256(repr(place(job)).encode()).hexdigest()[:20] + ".wav")


def fill(path, folder):
    """Make the sound of each job in a file, the lines of the same length together. Ready files stay."""
    jobs = [json.loads(line) for line in open(path)]
    jobs = [j for j in jobs if not shelf(folder, j).exists()]
    jobs.sort(key=lambda j: (int(j.get("take") or 0), len(words(j))))
    pathlib.Path(folder).mkdir(parents=True, exist_ok=True)
    for i in range(0, len(jobs), BATCH):
        start = time.time()
        many(jobs[i : i + BATCH])
        for job in jobs[i : i + BATCH]:
            _, sound, rate = READY.pop(place(job))
            part = shelf(folder, job).with_suffix(".part")
            soundfile.write(part, sound, rate, format="WAV", subtype="FLOAT")
            part.replace(shelf(folder, job))
        print(f"{min(i + BATCH, len(jobs))} of {len(jobs)}, {time.time() - start:.0f} s", flush=True)


def speak(job):
    folder = os.environ.get("L3_QWEN_SHELF")
    if folder:
        if not shelf(folder, job).exists():
            return dict(ok=True, end=True)
        text, (sound, rate) = words(job), soundfile.read(shelf(folder, job), dtype="float32")
    else:
        if place(job) not in READY:  # one take is not enough for this line, so make some more takes at the same time
            many([dict(job, take=int(job.get("take") or 0) + i) for i in range(AGAIN)])
        text, sound, rate = READY[place(job)]
    audio = np.clip(sound, -1, 1).astype(np.float32)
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
            job = json.loads(line)
            if not job.get("many"):
                answer = speak(job)
            else:
                answer = dict(ok=True)
                if not os.environ.get("L3_QWEN_SHELF"):
                    many(job["many"])
        except Exception as e:  # one bad line must not stop a long run
            answer = dict(ok=False, error=f"{type(e).__name__}: {e}")
        print(json.dumps(answer, ensure_ascii=False), file=keep, flush=True)


if __name__ == "__main__":
    fill(*sys.argv[1:3]) if len(sys.argv) > 2 else main()
