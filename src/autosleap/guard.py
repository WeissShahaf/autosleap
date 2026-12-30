"""Stops a command, with everything it started, as soon as AutoSLEAP is gone.

AutoSLEAP keeps the input of every job open. The input ends when AutoSLEAP does, even if it was
killed, and that works in the same way on Windows, macOS and Linux.
"""

import os
import subprocess
import sys
import threading

from autosleap.jobs import stop


def take_input() -> int:
    """Move the input away, so nothing else reads it, and return its new number.

    Libraries can hang if they look at an input that a thread is waiting on. It is never closed,
    because Windows would wait there for the thread, and so forever.
    """
    pipe = os.dup(0)
    with open(os.devnull) as nothing:
        os.dup2(nothing.fileno(), 0)
    return pipe


def watch(pipe: int) -> None:
    """Stop this process and what it started when the input ends."""
    threading.Thread(target=_wait_and_stop, args=[pipe], daemon=True).start()


def _wait_and_stop(pipe: int) -> None:
    while os.read(pipe, 1024):
        pass
    stop(os.getpid())
    os._exit(1)


def main() -> int:
    """Run the command that is given and return its exit code."""
    watch(take_input())
    code = subprocess.run(sys.argv[1:], check=False, stdin=subprocess.DEVNULL).returncode
    return code if code >= 0 else 128 - code  # a signal ended it, on macOS and Linux


if __name__ == "__main__":
    sys.exit(main())
