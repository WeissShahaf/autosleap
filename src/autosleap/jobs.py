"""Run SLEAP commands one at a time, with progress, a log file and cancel.

The runner uses a thread, so it works in a script and next to a browser front-end. Read a job's
state, progress and lines at any time, from any thread.
"""

import atexit
import contextlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import uuid
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from pathlib import Path

from autosleap.commands import hide

LINES_KEPT = 1000
# SLEAP breaks its messages at 80 characters by default, which cuts the reason for a failure.
COLUMNS = "500"
# Wide enough that it can't break a secret over two lines either, where it wouldn't be found.
SECRET_COLUMNS = "10000"
# Colours and links for a terminal. SLEAP prints them into a pipe too if FORCE_COLOR is set.
TERMINAL_CODES = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\))")


class State(StrEnum):
    """Where a job is in its life."""

    WAITING = "waiting"
    RUNNING = "running"
    FINISHED = "finished"
    FAILED = "failed"
    CANCELLED = "cancelled"
    SKIPPED = "skipped"  # only for a video in a batch


@dataclass(frozen=True)
class Progress:
    """How far SLEAP is, from its own progress messages."""

    done: int
    total: int | None
    rate: float
    seconds_left: float


@dataclass(eq=False)
class Job:
    """One command to run, and what became of it."""

    arguments: Sequence[str]
    outputs: Sequence[Path] = ()  # files or folders that must exist afterwards
    writes: Sequence[Path] = ()  # everything it was asked to write, whether it does or not
    fresh: Sequence[Path] = ()  # must not exist when it starts, or something would be lost
    secrets: Sequence[str] = ()
    folder: Path | None = None  # where the command runs, by default AutoSLEAP's data folder
    # One line for AutoSLEAP's own worker. A SLEAP command gets no input.
    input: str | None = field(default=None, repr=False)
    temporary: Sequence[Path] = ()  # folders to delete when the job has ended
    results: list[dict] = field(default_factory=list)  # what AutoSLEAP's own worker reported
    state: State = State.WAITING
    reason: str = ""
    progress: Progress | None = None
    log: Path | None = None
    lines: deque[str] = field(default_factory=lambda: deque(maxlen=LINES_KEPT))
    ended: threading.Event = field(default_factory=threading.Event)
    _process: subprocess.Popen | None = None
    _cancelled: bool = False
    _error: str = ""

    @property
    def shown(self) -> str:
        """The command as text for people, without secrets. Never run this text."""
        return subprocess.list2cmdline([hide(item, self.secrets) for item in self.arguments])


class JobRunner:
    """Runs jobs in the order they were added, one at a time."""

    def __init__(self, data: Path | None = None) -> None:
        self.data = (data or data_folder()).absolute()
        self.jobs: list[Job] = []
        self._closed = False
        self._changed = threading.Condition(threading.RLock())
        self._thread = threading.Thread(target=self._work, name="autosleap-jobs", daemon=True)
        self._thread.start()
        atexit.register(self.close)

    def add(self, job: Job) -> Job:
        """Put a job at the end of the queue."""
        with self._changed:
            if self._closed:
                raise RuntimeError("AutoSLEAP is closing")
            self.jobs.append(job)
            self._changed.notify_all()
        return job

    def cancel(self, job: Job) -> None:
        """Stop a job and every process it started, or take it out of the queue."""
        with self._changed:
            if job.state is State.WAITING:
                self._end(job, State.CANCELLED)
            elif job.state is State.RUNNING:
                job._cancelled = True
                if job._process:
                    stop(job._process.pid)

    def close(self) -> None:
        """Cancel everything. Also runs when Python exits."""
        with self._changed:
            self._closed = True
            for job in self.jobs:
                self.cancel(job)
            self._changed.notify_all()
        self._thread.join(timeout=10)
        atexit.unregister(self.close)

    def _work(self) -> None:
        while job := self._next():
            try:
                self._run(job)
            except Exception as error:  # noqa: BLE001 - the jobs after this one must still run
                if job._process:
                    stop(job._process.pid)
                self._end(job, State.FAILED, hide(f"The job could not run: {error}", job.secrets))

    def _next(self) -> Job | None:
        with self._changed:
            while not self._closed:
                for job in self.jobs:
                    if job.state is State.WAITING:
                        job.state = State.RUNNING
                        return job
                self._changed.wait()
        return None

    def _run(self, job: Job) -> None:
        # Only this environment's SLEAP, never another one that happens to be on the PATH.
        program = shutil.which(job.arguments[0], path=str(Path(sys.executable).parent))
        if not program:
            return self._end(job, State.FAILED, f"{job.arguments[0]} is not installed")
        for path in job.fresh:
            if path.is_file() or (path.is_dir() and any(path.iterdir())):
                reason = f"{path} was made after you pressed Run. Run it again to replace it."
                return self._end(job, State.FAILED, reason)
        folder = (job.folder or self.data).absolute()
        outputs = [Path(path).absolute() for path in job.outputs]
        for needed in (
            folder,
            self.data / "logs",
            *(path.parent for path in (*outputs, *job.writes)),
        ):
            needed.mkdir(parents=True, exist_ok=True)
        before = [_stamp(path) for path in outputs]
        name = f"{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:8]}.log"
        job.log = self.data / "logs" / name

        with job.log.open("w", encoding="utf-8") as log:
            print(job.shown, file=log, flush=True)
            with self._changed:
                if not job._cancelled:
                    command = [program, *job.arguments[1:]]
                    if job.input is None:  # the worker looks after itself
                        command = [sys.executable, "-m", "autosleap.guard", *command]
                    job._process = _start(command, folder, job)
            code = _follow(job, log) if job._process else None
        for path in job.temporary:
            shutil.rmtree(path, ignore_errors=True)

        written = zip(outputs, before, strict=True)
        missing = [str(path) for path, old in written if _stamp(path) in (None, old)]
        if job._cancelled:
            self._end(job, State.CANCELLED)
        elif code:
            self._end(job, State.FAILED, _reason(job, code))
        elif missing:
            self._end(job, State.FAILED, f"SLEAP did not write {', '.join(missing)}")
        else:
            self._end(job, State.FINISHED)

    def _end(self, job: Job, state: State, reason: str = "") -> None:
        with self._changed:
            job.reason = reason
            job.state = state
            job.ended.set()


def data_folder() -> Path:
    """The user's own folder for AutoSLEAP's data."""
    home = Path.home()
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or home / "AppData" / "Local") / "AutoSLEAP"
    if sys.platform == "darwin":
        return home / "Library" / "Application Support" / "AutoSLEAP"
    return Path(os.environ.get("XDG_DATA_HOME") or home / ".local" / "share") / "autosleap"


def _start(arguments: list[str], folder: Path, job: Job) -> subprocess.Popen:
    environment = os.environ | {
        "PYTHONIOENCODING": "utf-8",
        "PYTHONUNBUFFERED": "1",
        "COLUMNS": SECRET_COLUMNS if job.secrets else COLUMNS,
    }
    return subprocess.Popen(
        arguments,
        cwd=folder,
        env=environment,
        stdin=subprocess.PIPE,  # stays open, and its end tells that AutoSLEAP is gone
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        encoding="utf-8",
        errors="replace",
        # No console window on Windows; elsewhere a process group, so cancel reaches the children.
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        start_new_session=sys.platform != "win32",
    )


def stop(pid: int) -> None:
    """End a process and every process it started."""
    if sys.platform == "win32":
        taskkill = Path(os.environ["SYSTEMROOT"]) / "System32" / "taskkill.exe"
        subprocess.run(
            [taskkill, "/PID", str(pid), "/T", "/F"],
            check=False,
            capture_output=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    else:
        # A Mac answers PermissionError when only ended processes are left in the group.
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(pid, signal.SIGKILL)


def _follow(job: Job, log) -> int:
    """Read the output until the process ends, and return its exit code."""
    with job._process as process:
        if job.input is not None:
            with contextlib.suppress(OSError):  # it ended already, and its output says why
                print(job.input, file=process.stdin, flush=True)
        for line in process.stdout:
            line = TERMINAL_CODES.sub("", line)
            message = _message(line)
            if "autosleap" in message:
                job.results.append(message["autosleap"])
                job.progress = None  # it was about the video or step before this one
                continue
            if "n_processed" in message:
                job.progress = Progress(
                    message["n_processed"],
                    message.get("n_total"),
                    message.get("rate") or 0.0,
                    message.get("eta") or 0.0,
                )
                continue
            # Without the filling that SLEAP puts in its wide message boxes.
            line = re.sub(r" {50,}|─{50,}", " ", hide(line.rstrip(), job.secrets))
            if message.get("error"):
                text = message.get("message") or message.get("type") or ""
                job._error = hide(str(text), job.secrets)
            job.lines.append(line)
            print(line, file=log, flush=True)
    return process.returncode


def _message(line: str) -> dict:
    """The JSON object on a line that `--gui` printed, or an empty one."""
    if line.startswith("{"):
        with contextlib.suppress(ValueError):
            return json.loads(line)
    return {}


def _reason(job: Job, code: int) -> str:
    if job._error:
        return job._error
    for line in reversed(job.lines):
        if re.search(r"\w", line):
            return line.strip(" │|")
    return f"The command stopped with exit code {code}"


def _stamp(path: Path) -> tuple[int, int] | None:
    """Changes when a file is written again. None if there is nothing."""
    if path.is_dir():
        # Rewriting a file doesn't change its folder, so look at what is inside.
        files = [entry.stat() for entry in path.rglob("*") if entry.is_file()]
        return (max(file.st_mtime_ns for file in files), len(files)) if files else None
    return (path.stat().st_mtime_ns, path.stat().st_size) if path.exists() else None
