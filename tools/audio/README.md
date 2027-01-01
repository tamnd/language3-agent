# l3audio

This tool makes the sound of the lessons of Language 3.0. It uses only free engines and free voices, and it runs on a computer without a graphics card. It sends no text to a paid service.

A program made the voices. A program also checks them. No person has listened to a clip for its record, so each record says `"listener": null`.

## What it makes

For each line of text it makes a clip at natural speed and a clip at learner speed. It also writes the times of the words and a JSON record. The record has the engine, the version, the voice, the licence, the checks and the SHA-256 of each file.

It can join the lines to one track. A talk starts with a short soft sound. The pauses between the speakers are 0.4 to 0.7 seconds long and not always equal. A second track has a gap after each line, and the learner says the line again in the gap.

The master is WAV, 48 kHz, one channel, 24 bit. The file for the reader is AAC (`.m4a`) at 64 kbit/s. The loudness is -16 LUFS, and the true peak is at most -1 dBTP. The tool measures the loudness of the one channel, as ffmpeg does for a mono file.

## Set up

```
sh setup.sh
```

The script needs Python 3.12 and ffmpeg. It puts the engines and the models in this folder, about 13 GB. The versions are fixed. If ffmpeg is not in the path, set `L3_FFMPEG`.

Whisper can run on another computer. Copy the folder `l3audio` there, install `faster-whisper`, and set `L3_EAR_COMMAND` to the command that starts it, for example `ssh HOST "cd FOLDER && nice venv/bin/python -m l3audio.ear"`. The tool then sends each clip there and gets the words back.

Qwen3-TTS is slow without a graphics card, so another computer can make its sounds before. Copy the folder `l3audio` there, install the packages that `setup.sh` lists for `venv/qwen`, and run `python l3audio/workers/qwen_worker.py JOBS.jsonl SHELF`. A job is `{"language": "zh", "voice": "vivian", "text": "老板。", "take": 0}`, and the sound of each job becomes a file in `SHELF`. Copy this folder back and set `L3_QWEN_SHELF` to it: then the tool takes the sounds from there and does not load the model. `L3_BATCH` is the number of lines in one batch. A smaller number needs less memory. The first start writes the weights of the model to the folder `qwen-flat`, about 3 GB, or to `L3_QWEN_FLAT`.

## Use

All tracks of a book, from the list that the handbook makes (`Book.tracks`):

```
sh l3audio.sh tracks vi-from-en-a1.json --out audio
```

This writes:

- `audio/tracks/vi/ID.m4a`: the tracks. The ID comes only from what is in the track: the language, the voices, the texts, the gaps.
- `audio/NAME/01-01.m4a`: the same files under the numbers of the book. NAME is the name in `book.yaml`, as `vi-from-en-a1`. The handbook looks for the sound of a book in this place. A talk, words, sounds and a story also have `01-01.slow.m4a` and `01-01.repeat.m4a`. Each track has a JSON file with the times of the lines and the words.
- `audio/NAME/index.json`: the ID, the length and the SHA-256 of each track.
- `audio/clips/`: the WAV file, the AAC file and the record of each spoken line. A line that two books share is there one time. The key of a clip is a hash of the engine, the voice, the reading and the text.
- `audio/masters/`: the WAV file of each track, only with the option `--masters`.

A book can move to another folder, or get another name, and no sound is made again. Run the command again after a change: only the new lines need the engine. With `--only 01` it makes one unit, and with `--only 01-01` one track.

The list has `name`, `target` and `tracks`. Each track has `id`, `kind`, `title` and `lines`. Each line has `speaker`, `voice`, `text`, `gap`, and `reading` if the text has one. The `voice` is the one of `book.yaml`: `f1`, `f2`, `m1` and so on. The table `slots` in `voices.json` says which voice of which engine that is.

One archive for each book, for a release:

```
sh l3audio.sh pack vi-from-en-a1.json --audio audio --out release
```

This writes `release/NAME-HASH.tar.gz` with the folder `NAME/` in it: the tracks with their slow and repeat versions, a JSON file for each of them, and `index.json`, which has the voice, the engine, the licence and the hash of the text of each line. The hash in the name is the first part of the SHA-256 of the archive. It also puts a row for the book into `release/audio.toml`. This is the form of `docs/audio.md` in the handbook. The command stops when a track of the book is not there or has another text.

Lines from a file:

```
sh l3audio.sh make example.jsonl --out out
sh l3audio.sh join --out out --language vi --ids vi-1,vi-2 --name talk --gaps
sh l3audio.sh check out
```

A line is `{"id": "vi-1", "language": "vi", "speaker": "minh", "text": "Chào em!"}`. It can also have `reading`, `ipa`, `words`, or `voice` with the name of a voice from `voices.json`.

A table that compares the voices of a language, for a new voice or a new engine:

```
sh l3audio.sh audition lines.jsonl --out try --voices en-f1,en-f2 --json try.json
```

As the engine of `lhb voice`:

```
lhb voice --engine "sh /path/to/l3audio.sh say"
```

A voice of Kokoro or of Kitten TTS can be a mixture of voices, as `seoyeon:0.5+ja/yuki:0.5`. The numbers are the shares, and `ja/` takes a voice from another language. So a cast can have more people than the engine has voices. The mixture has no real speaker.

## The files

| File | What it does |
| --- | --- |
| `voices.json` | the engines, the voices, their licences, and which person has which voice |
| `l3audio/phones.py` | the sounds of Latin, Esperanto and Sindarin from the letters |
| `l3audio/spelling.py` | the sounds of Spanish, Portuguese, French, Italian, German, Hindi and Korean, from espeak-ng |
| `l3audio/make.py` | the clips: up to four takes, the best one stays; the checks; the cache |
| `l3audio/ear.py` | what Whisper and the model of sounds hear, against the text |
| `l3audio/sound.py` | loudness, limiter, ends, pace, files |
| `l3audio/join.py`, `l3audio/tracks.py` | the tracks |
| `l3audio/pack.py` | the archive of a book |
| `l3audio/pitch.py`, `l3audio/measure.py` | tests of tones, accents and pace |
| `l3audio/audition.py` | the table that compares the voices of a language |
| `l3audio/workers/` | one small program for each engine, each in its own environment |

## The checks of a clip

- `loudness`, `peak`: within 0.7 LU of -16 LUFS, and not over -0.95 dBTP.
- `silence`: 0.03 to 0.4 seconds before the voice, 0.05 to 0.6 seconds after it.
- `ends`: the engine did not cut the first or the last sound.
- `pace`: not faster than a learner can follow. If the engine is too fast, the tool makes the clip slower and keeps the pitch.
- `words`: each word has a time, in the right order.
- `recognised`: Whisper large-v3-turbo writes what it hears. At most 15 percent of the words or syllables can be different. For a single Vietnamese syllable or an English letter, Whisper chooses between this word and the words with another tone, or the other letters. Whisper writes a single Chinese syllable with any sign of this sound, so for the voices of Qwen it judges only the sound, and the pitch must show the tone. For Latin, Esperanto and Sindarin a second model writes the sounds in IPA, and at most a quarter of the sounds can be different. If a line has fewer than 8 sounds and two of them are different, the record says `unsure`: a person must listen to it. That model does not judge the length of a vowel. We measured the length by itself, with pairs such as `malum` and `mālum`: the time between the two consonants grows from 0.16 to 0.26 s, so a long vowel is about twice as long as a short one.
- `register`: the clip has the usual pitch of this voice. VieNeu can say one line much higher than the next. The tool then makes a new take and does not spend the time of Whisper on the bad one.
- `reading`: the engine reads the Japanese or Chinese signs as the lesson writes them.

Whisper first hears about ten lines in one look, because one look costs the same for one line and for ten. A line with no mistake is ready, and its record says `"look": "together"`. Each other line, and each line of one or two words, gets its own look and up to four takes.

A failed check does not stop the run. The clip stays, and the last line of the output counts the lines with a problem. A person must listen to these lines first.

## Tests

```
uv run pytest tools/audio/tests
```

Run this in the main folder of the repository. The tests of the rules for sounds and spelling need only Python. The tests of the sound and of the tracks need numpy, scipy, soundfile and ffmpeg. If one of these is not there, pytest skips them. No test needs an engine or a model.

## Licences

The code has the licence of the repository. The audio is CC BY-SA 4.0, and commercial use is permitted. The engines, their models and their voices are not in the repository. `setup.sh` gets them, each with a fixed version.

| Engine | Used for | Code | Weights and voices | From where the voices come |
| --- | --- | --- | --- | --- |
| [VieNeu-TTS v3 Turbo](https://huggingface.co/pnnbao-ump/VieNeu-TTS-v3-Turbo) | Vietnamese | Apache-2.0 | Apache-2.0 | The page says that the speakers agreed, and that commercial use of the audio is permitted. It does not name the data |
| [Kokoro-82M v1.0](https://huggingface.co/hexgrad/Kokoro-82M) | English, Japanese, Latin, Esperanto, Sindarin | Apache-2.0 | Apache-2.0 | The page says: only data that is free or has a permissive licence, and sound from other speech engines. Two parts need a credit: Koniwa (CC BY 3.0) and SIWIS (CC BY 4.0) |
| [Kokoro-82M v1.1-zh](https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh) | Chinese | Apache-2.0 | Apache-2.0 | The page says that LongMaoData gave the recordings of 100 speakers |
| [Kitten TTS 2 Mini](https://huggingface.co/KittenML/kitten-tts-2-mini) | Korean, Spanish, Portuguese, French, German, Italian, Hindi | Apache-2.0 | Apache-2.0 | The page does not say from whom the voices come. It names no real person. The list of symbols in `spelling.py` comes from the package `kittenml` (Apache-2.0) |
| [Qwen3-TTS 0.6B CustomVoice](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice) | Korean, Chinese | Apache-2.0 | Apache-2.0 | The page describes nine voices. It does not say from whom they come, and it names no real person |
| [Irodori-TTS v5 Small](https://huggingface.co/Aratako/Irodori-TTS-v5-Small-Quantized) | Japanese | MIT | MIT | This tool designs each voice from a description in words, so it is the voice of no real person |
| [wav2vec2 XLSR-53 espeak](https://huggingface.co/facebook/wav2vec2-xlsr-53-espeak-cv-ft) | the check only | Apache-2.0 | Apache-2.0 | |
| [Whisper large-v3-turbo](https://huggingface.co/deepdml/faster-whisper-large-v3-turbo-ct2) | the check only | MIT | MIT | |

The record of each clip has the credit line for its voice. VieNeu and Irodori put a mark into the sound that a person cannot hear and a program can find.

The option `setup.sh compare` also gets LatinLingo. It served for a comparison, and no lesson uses it. Do not put an engine into `voices.json` before you read the licence of its weights: many free engines forbid commercial use.
