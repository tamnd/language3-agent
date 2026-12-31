"""Leave out the tests that need numpy, scipy, soundfile or ffmpeg when these are not there."""

import importlib.util
import os
import shutil

parts = ("numpy", "scipy", "soundfile")
if any(importlib.util.find_spec(p) is None for p in parts) or not shutil.which(os.environ.get("L3_FFMPEG", "ffmpeg")):
    collect_ignore = ["test_audio_make.py", "test_audio_sound.py", "test_audio_join.py", "test_audio_tracks.py"]


def pytest_report_header():
    return f"audio tool: left out {', '.join(collect_ignore)}" if "collect_ignore" in globals() else None
