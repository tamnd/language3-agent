"""The computer that does the heavy work: another host with ssh and rsync, or this computer.

The environment says which one:

LANGUAGE3_HOST         the name for ssh. When it is empty, the work runs on this computer
LANGUAGE3_HOST_FOLDER  the folder of the work, below the home folder there (.cache/language3)
LANGUAGE3_HOST_PATH    more folders for PATH there, with `:` between them. Without `/` they are below the home folder
LANGUAGE3_HOST_JOBS    how many heavy commands can run at the same time in this folder of the work. The others wait
"""

import os
import pathlib
import shlex
import subprocess

# What a computer makes by itself. A sync must not send these folders, and it must not remove them from the host.
MADE = ("/.git", "/build", "/dist", ".venv", "node_modules", "__pycache__", ".pytest_cache", ".ruff_cache")


# Take one of the places $1 in the folder $2, and keep it until the shell ends.
PLACE = '''place() {
  command -v flock >/dev/null || { echo "LANGUAGE3_HOST_JOBS needs the program flock on the host" >&2; exit 1; }
  mkdir -p "$2"
  for ((turn = 0; turn < 300; turn++)); do
    for ((n = 1; n <= $1; n++)); do
      exec 9>"$2/$n"
      if flock -n 9; then return; fi
    done
    if ((turn == 0)); then echo "wait for a free place on the host"; fi
    sleep 3
  done
  echo "no free place in 15 minutes" >&2
  exit 1
}'''


class Host:
    def __init__(self, name="", folder="", path="", jobs=""):
        if name.startswith("-"):
            raise ValueError(f"{name} is not the name of a host")
        if jobs and not (jobs.isdecimal() and int(jobs)):
            raise ValueError(f"LANGUAGE3_HOST_JOBS is {jobs}, and it must be a number from 1")
        self.name, self.folder, self.jobs = name, folder or ".cache/language3", int(jobs or 0)
        self.path = [p for p in path.split(":") if p]

    @classmethod
    def from_environment(cls):
        return cls(*(os.environ.get(f"LANGUAGE3_HOST{x}", "") for x in ("", "_FOLDER", "_PATH", "_JOBS")))

    def script(self, folder, script, heavy=False):
        """The text of a script that runs in a folder of the work. It stops at the first error. A heavy one waits for
        a place."""
        lines = ["set -euo pipefail", 'cd "$HOME"']
        for p in reversed(self.path):
            start = "" if p.startswith("/") else '"$HOME"/'
            lines.append(f'export PATH={start}{shlex.quote(p)}:"$PATH"')
        if heavy and self.jobs:
            lines += [PLACE, f"place {self.jobs} {shlex.quote(f'{self.folder}/places')}"]
        whole = shlex.quote(f"{self.folder}/{folder}")
        return "\n".join([*lines, f"mkdir -p {whole}", f"cd {whole}", script])

    def command(self, folder, script, heavy=False):
        text = self.script(folder, script, heavy)
        if not self.name:
            return ["bash", "-c", text]
        return ["ssh", "-o", "BatchMode=yes", self.name, f"bash -c {shlex.quote(text)}"]

    def address(self, path):
        """A path of the work in the form of rsync."""
        path = f"{self.folder}/{path}"
        return f"{self.name}:{path}" if self.name else str(pathlib.Path.home() / path)

    def run(self, folder, script, heavy=False):
        """Run the script and show what it prints. The result is its status."""
        return subprocess.run(self.command(folder, script, heavy), stdin=subprocess.DEVNULL).returncode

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
