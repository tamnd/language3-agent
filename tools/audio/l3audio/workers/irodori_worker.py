"""Speak Japanese with Irodori-TTS v5 Small. Same protocol as kokoro_worker.py. Runs in venv/speech.

The "voice" is the name of a WAV file in the folder voices/. This program made that file itself from a description in
words, so the voice belongs to no real person. A job with "caption" makes a new voice.
"""

import json
import os
import pathlib
import sys

HOME = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, os.environ.get("L3_IRODORI", str(HOME / "src/irodori")))

import soundfile  # noqa: E402
import torch  # noqa: E402

torch.set_num_threads(int(os.environ.get("L3_THREADS", "3")))
torch.set_flush_denormal(True)
REPO, KIND = "Aratako/Irodori-TTS-v5-Small-Quantized", "int8-weight-only/model.safetensors"
STEPS = int(os.environ.get("L3_STEPS", "24"))


def main():
    keep, sys.stdout = sys.stdout, sys.stderr
    from huggingface_hub import hf_hub_download
    from irodori_tts.inference_runtime import InferenceRuntime, RuntimeKey, SamplingRequest

    for name in ("tokenizer.json", "tokenizer_config.json"):
        hf_hub_download(REPO, f"tokenizer/{name}")
    run = InferenceRuntime.from_key(
        RuntimeKey(checkpoint=hf_hub_download(REPO, KIND), model_device="cpu", codec_device="cpu", pin_memory=False)
    )
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            job = json.loads(line)
            more = (
                dict(voice_caption=job["caption"])
                if job.get("caption")
                else dict(ref_wav=str(HOME / "voices" / job["voice"]))
            )
            text = job["reading"] if job.get("say_reading") else job["text"]
            r = run.synthesize(
                SamplingRequest(
                    text=text,
                    num_steps=STEPS,
                    seed=100 + int(job.get("take") or 0),
                    duration_scale=1 / float(job.get("speed") or 1),
                    style_caption=job.get("style"),
                    **more,
                ),
                log_fn=None,
            )
            audio = r.audio.squeeze().float().cpu().numpy()
            soundfile.write(job["out"], audio, r.sample_rate, subtype="FLOAT")
            answer = dict(ok=True, rate=r.sample_rate, seconds=round(len(audio) / r.sample_rate, 3))
        except Exception as e:
            answer = dict(ok=False, error=f"{type(e).__name__}: {e}")
        print(json.dumps(answer, ensure_ascii=False), file=keep, flush=True)


if __name__ == "__main__":
    main()
