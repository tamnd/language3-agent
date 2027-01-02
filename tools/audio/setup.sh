#!/bin/sh
# Set up l3audio in this folder: three Python environments and the models. Needs python3 (3.12) and ffmpeg. About 13 GB.
# sh setup.sh            the engines that the lessons use
# sh setup.sh compare    also the model LatinLingo, for the comparison only
set -e
cd "$(dirname "$0")"
export UV_NO_CACHE=1 HF_HOME="${HF_HOME:-$PWD/hf}" HF_HUB_DISABLE_TELEMETRY=1
mkdir -p venv src log voices
[ -d venv/uv ] || { python3 -m venv venv/uv; venv/uv/bin/pip install -q uv; }
U="venv/uv/bin/uv pip install -q --python"
CPU="--extra-index-url https://download.pytorch.org/whl/cpu"

[ -d venv/main ] || python3 -m venv venv/main
$U venv/main/bin/python vieneu==3.9.2 faster-whisper==1.2.1 ctranslate2==4.9.5 onnxruntime==1.32.0 soxr==1.2.0 scipy==1.18.1 soundfile==0.14.0 pyyaml \
  pypinyin==0.56.0 pyopenjtalk-plus==0.4.1.post11 pyworld==0.3.5 num2words==0.5.14 cn2an==0.5.24 "setuptools<80"

[ -d src/irodori ] || git clone -q --depth 1 https://github.com/Aratako/Irodori-TTS src/irodori
[ -d venv/speech ] || python3 -m venv venv/speech
# A tool of the Japanese engine asks for protobuf below 3.20. onnxruntime needs a newer one, and both work with it.
echo "protobuf>=4.25.8" > venv/overrides.txt
$U venv/speech/bin/python --overrides venv/overrides.txt $CPU torch==2.10.0+cpu torchaudio==2.10.0+cpu torchao==0.16.0 transformers==5.27.1 soxr==1.2.0 scipy==1.18.1 soundfile==0.14.0 onnxruntime==1.32.0 \
  kokoro==0.9.4 misaki==0.9.4 pypinyin==0.56.0 pypinyin-dict==0.9.0 jieba==0.42.1 cn2an==0.5.24 ordered-set==4.1.0 jaconv mojimoji fugashi==1.5.2 pyopenjtalk-plus==0.4.1.post11 \
  "en_core_web_sm @ https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl" \
  "safetensors>=0.7" sentencepiece llvmlite numba pyyaml tqdm peft unidic-lite==1.0.8 "dacvae @ git+https://github.com/facebookresearch/dacvae" \
  "silentcipher @ git+https://github.com/SesameAILabs/silentcipher.git@d46d7d0893a583d8968ab3a6626e2289faec9152"

# Qwen needs an older transformers. It borrows torch, librosa and the rest from venv/speech, so its own folder is small.
[ -d venv/qwen ] || python3 -m venv --without-pip venv/qwen
ls -d "$PWD"/venv/speech/lib/python3*/site-packages > "$(ls -d venv/qwen/lib/python3*/site-packages)/speech.pth"
$U venv/qwen/bin/python --no-deps transformers==4.57.3 "tokenizers>=0.22,<0.23" "huggingface-hub<1" accelerate==1.12.0 sox num2words==0.5.14 hf-xet filelock \
  qwen-tts==0.1.1  # without --no-deps it asks for gradio, and we need no web page

venv/main/bin/python - "$1" <<'P'
import pathlib
import sys
from huggingface_hub import snapshot_download as get
MODELS = [
    ("hexgrad/Kokoro-82M", "f3ff3571791e39611d31c381e3a41a3af07b4987", None),
    ("hexgrad/Kokoro-82M-v1.1-zh", "01e7505bd6a7a2ac4975463114c3a7650a9f7218", None),
    ("KittenML/kitten-tts-2-mini", "8e89ae2a718ee4bb893c67d67657e520e6112faf", ["vocab.json", "config.json", "kitten_tts_2_mini.onnx", "voices_*.npz"]),
    ("Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice", "85e237c12c027371202489a0ec509ded67b5e4b5", None),
    ("pnnbao-ump/VieNeu-TTS-v3-Turbo", "b5daee790bf7f94da74232259b4d8388dd2b80a7", None),
    ("OpenMOSS-Team/MOSS-Audio-Tokenizer-Nano-ONNX", "ceff0d0749bfb3fa2d61149794ec6feef0d1e1ae", None),
    ("deepdml/faster-whisper-large-v3-turbo-ct2", "4df90f75321148c3a29a9e2351b7ddf8f5b115a8", None),
    ("facebook/wav2vec2-xlsr-53-espeak-cv-ft", "2c733782da5604684829819a5eb744c193fe9398", ["config.json", "vocab.json", "pytorch_model.bin"]),
    ("Aratako/Irodori-TTS-v5-Small-Quantized", "2863dc44857293adfc90f3a54fb1480f38d6adea", ["int8-weight-only/*", "tokenizer/*"]),
    ("Aratako/Semantic-DACVAE-Japanese-32dim", "2ad9673b0a5e8c81a387e50fe5a83b5d9af97444", None),
    ("sony/silentcipher", "a1c4d021905e0dc5b24be5f68db5fc4dba410ee1", None),
]
if sys.argv[1:] == ["compare"]:
    MODELS += [("tlousky/latinlingo-classical-latin-tts", "502e398ccc14a229bd68497e925c1c04d7059e2d", None)]
for repo, revision, only in MODELS:
    folder = pathlib.Path(get(repo, revision=revision, allow_patterns=only))
    main = folder.parents[1] / "refs" / "main"  # the engines ask for "main", and they work without a network
    main.parent.mkdir(exist_ok=True)
    main.write_text(revision)
    print(folder)
P
echo "l3audio is ready. Try: sh l3audio.sh make example.jsonl --out out"
