#!/bin/sh
# l3audio: sh l3audio.sh make lines.jsonl --out DIR
here=$(cd "$(dirname "$0")" && pwd)
export HF_HOME="${HF_HOME:-$here/hf}" HF_HUB_OFFLINE="${HF_HUB_OFFLINE:-1}" HF_HUB_DISABLE_TELEMETRY=1
export L3_THREADS="${L3_THREADS:-3}" OMP_NUM_THREADS="${L3_THREADS:-3}" OMP_WAIT_POLICY=PASSIVE
mkdir -p "$here/log"
export PYTHONPATH="$here"
exec nice -n 10 "$here/venv/main/bin/python" -m l3audio "$@"
