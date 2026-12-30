# Engines and recognisers for `lhb voice`

`lhb voice` starts two programs that you choose: an engine that makes clips, and a recogniser that writes what it hears. These small scripts connect the ones that we use. The main [README](../../README.md#clips-of-speech) says what such a script reads and prints. Another engine needs a script as short as these.

| Script | What it does |
| --- | --- |
| `piper_engine.py` | Makes the clips with a voice of Piper |
| `copy_engine.py` | Takes the clips that another computer made |
| `whisper_recogniser.py` | Hears the clips with faster-whisper |
| `replay_recogniser.py` | Repeats the answers that a recogniser gave on another computer |
| `sample_clips.py` | Downloads clips of real people, to test a recogniser |
| `recogniser_rates.py` | Shows how often a recogniser is wrong, and if the limit `wrong_letters` fits |

`lhb` needs none of these programs, so install the ones that you use into an own environment: `piper-tts` for Piper, and `faster-whisper` for the recogniser. The version 1.2.1 of `faster-whisper` does not work with the newest version of `av`, so install it with `"av<18"`. Read the licence of a model and of its voice before you publish a clip. The programs run on your computer and send nothing. `sample_clips.py` is the only script here that uses the network.

## Make and hear the clips of a unit

```sh
uv run lhb voice vi a1-u01 --voice s-f1.yaml --out audio \
  --engine "ENVIRONMENT/bin/python tools/voice/piper_engine.py VOICE.onnx" \
  --recogniser "ENVIRONMENT/bin/python tools/voice/whisper_recogniser.py MODEL_FOLDER --name faster-whisper-small@VERSION"
```

Give the name of the model with its version, because the record of each clip keeps it. The model is a folder on your computer, and the script downloads no model.

When the engine is on another computer, copy the clips and the answers here, and use the two scripts that repeat them:

```sh
uv run lhb voice vi a1-u01 --voice s-f1.yaml --out audio \
  --engine "python3 tools/voice/copy_engine.py CLIPS" \
  --recogniser "python3 tools/voice/replay_recogniser.py heard.jsonl"
```

`copy_engine.py` finds a clip by its name, as `vi-a1-u01-s01-s-f1.wav`. When a clip is not there, it writes no clip, and `lhb voice` names it.

## Measure a recogniser

A recogniser is wrong about good clips too. Before you trust it for a new language, look at what it does with the voices of people:

```sh
python3 -I tools/voice/sample_clips.py SAMPLE --language vi --count 20
ENVIRONMENT/bin/python tools/voice/whisper_recogniser.py MODEL_FOLDER --name NAME < SAMPLE/clips.jsonl > heard.jsonl
uv run python tools/voice/recogniser_rates.py --courses ../language3-courses --clips SAMPLE/clips.jsonl --heard heard.jsonl
```

`sample_clips.py` takes sentences of [FLEURS](https://huggingface.co/datasets/google/fleurs) (CC BY 4.0) and single words of [Lingua Libre](https://lingualibre.org) from Wikimedia Commons. Commons allows only few requests, so the script waits 5 seconds after each word, and it stops when the server asks for this. `clips.jsonl` has the text, the licence and the address of each clip. The clips are for a measurement. Do not put them into a course: this needs the credit and the terms of each clip.

`recogniser_rates.py` can also read the records that `lhb voice` wrote: `recogniser_rates.py --courses ../language3-courses audio`. For each language it prints how many clips are above each limit. The last line compares each text with the texts of the other clips. A good limit is above most good clips and below nearly all wrong texts. The limit in use is `wrong_letters` in [lhb/voice.json](../../lhb/voice.json).
