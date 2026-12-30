"""Commands and requests with a dry run: `read` and `get` always run, `do` and `send` only with `go`."""

import json
import re
import shlex
import subprocess
import sys
import time


class CommandError(RuntimeError):
    pass


def run(*args, cwd=None, stdin=None):
    """The text that a command prints. A command that fails stops the tool."""
    try:
        done = subprocess.run(args, cwd=cwd, input=stdin, capture_output=True, text=True, encoding="utf-8")
    except OSError as e:
        raise CommandError(f"{args[0]} did not start: {e}") from None
    if done.returncode:
        raise CommandError(f"{shlex.join(args[:5])} failed\n{done.stdout[-600:]}{done.stderr[-900:]}".rstrip())
    return done.stdout.strip()


class Shell:
    """Commands in one folder."""

    def __init__(self, folder, go=False):
        self.folder, self.go = folder, go

    def read(self, *args):
        return run(*args, cwd=self.folder)

    def do(self, *args):
        if self.go:
            return run(*args, cwd=self.folder)
        print(f"would run: {shlex.join(args)}")
        return ""


class GitHub:
    """Requests to the API with the program `gh`, which has the account."""

    def __init__(self, go=False, wait=20):
        self.go, self.wait = go, wait

    def get(self, path):
        """The answer to a request that changes nothing. A list comes with all its pages."""
        out = json.loads(self._call("gh", "api", "--paginate", "--slurp", path))
        return [x for page in out for x in page] if isinstance(out[0], list) else out[0]

    def send(self, method, path, **data):
        """A request that changes something. In a dry run it only says what it would send."""
        if not self.go:
            print(f"would send: {method} {path}")
            for name, value in data.items():
                print("\n".join(f"    {x}" for x in f"{name}: {value}".splitlines()))
            return {"number": "?", "id": "?"}
        text = self._call("gh", "api", "-X", method, path, "--input", "-", stdin=json.dumps(data))
        print(f"sent: {method} {path}")
        return json.loads(text or "{}")

    def _call(self, *args, stdin=None):
        """GitHub limits the number of requests in a minute, so wait and try again after this one error."""
        for turn in range(1, 6):
            try:
                return run(*args, stdin=stdin)
            except CommandError as e:
                if "rate limit" not in str(e).lower() or turn == 5:
                    raise
                print(f"GitHub limits the requests: wait {self.wait * turn} s", file=sys.stderr)
                time.sleep(self.wait * turn)


def repository(address):
    """The part `owner/name` in the address of a remote."""
    m = re.search(r"github\.com[:/]([^/\s]+/[^/\s]+?)(\.git)?/?$", address.strip())
    if not m:
        raise CommandError(f"{address} is not an address of GitHub")
    return m[1]
