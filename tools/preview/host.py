"""The computer that does the heavy work: another host with ssh and rsync, or this computer.

The environment says which one:

LANGUAGE3_HOST         the name for ssh. When it is empty, the work runs on this computer
LANGUAGE3_HOST_FOLDER  the folder of the work, below the home folder there (.cache/language3)
LANGUAGE3_HOST_PATH    more folders for PATH there, with `:` between them. Without `/` they are below the home folder
"""

import os
import pathlib
import shlex
import subprocess

# What a computer makes by itself. A sync must not send these folders, and it must not remove them from the host.
MADE = ("/.git", "/build", "/dist", ".venv", "node_modules", "__pycache__", ".pytest_cache", ".ruff_cache")


class Host:
    def __init__(self, name="", folder="", path=""):
        if name.startswith("-"):
            raise ValueError(f"{name} is not the name of a host")
        self.name, self.folder = name, folder or ".cache/language3"
        self.path = [p for p in path.split(":") if p]

    @classmethod
    def from_environment(cls):
        return cls(*(os.environ.get(f"LANGUAGE3_HOST{x}", "") for x in ("", "_FOLDER", "_PATH")))

    def script(self, folder, script):
        """The text of a script that runs in a folder of the work. It stops at the first error."""
        lines = ["set -euo pipefail", 'cd "$HOME"']
        for p in reversed(self.path):
            start = "" if p.startswith("/") else '"$HOME"/'
            lines.append(f'export PATH={start}{shlex.quote(p)}:"$PATH"')
        whole = shlex.quote(f"{self.folder}/{folder}")
        return "\n".join([*lines, f"mkdir -p {whole}", f"cd {whole}", script])

    def command(self, folder, script):
        text = self.script(folder, script)
        if not self.name:
            return ["bash", "-c", text]
        return ["ssh", "-o", "BatchMode=yes", self.name, f"bash -c {shlex.quote(text)}"]

    def address(self, path):
        """A path of the work in the form of rsync."""
        path = f"{self.folder}/{path}"
        return f"{self.name}:{path}" if self.name else str(pathlib.Path.home() / path)

    def run(self, folder, script):
        """Run the script and show what it prints. The result is its status."""
        return subprocess.run(self.command(folder, script), stdin=subprocess.DEVNULL).returncode

    def send(self, source, path, delete=True, exclude=MADE):
        """Make a folder of the work equal to a folder of this computer. The files get the owner of the folder there."""
        subprocess.run([*rsync(delete, exclude), f"{source}/", f"{self.address(path)}/"], check=True)

    def fetch(self, path, target, delete=False):
        target.mkdir(parents=True, exist_ok=True)
        subprocess.run([*rsync(delete), f"{self.address(path)}/", f"{target}/"], check=True)


def rsync(delete=False, exclude=()):
    # The checksum finds a change that has the same size and the same time as the old file.
    return ["rsync", "-a", "--checksum", "--no-owner", "--no-group", *(["--delete"] if delete else []),
            *(f"--exclude={x}" for x in exclude)]
