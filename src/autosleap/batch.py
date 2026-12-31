"""Run videos through models: predict, export and render, each model loaded once."""

import json
import os
import sys
import uuid
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from autosleap.commands import load_commands
from autosleap.jobs import Job, JobRunner, State
from autosleap.library import Library, Model, ModelError

# What a folder is searched for. A file of any other type that SLEAP reads can be chosen itself.
VIDEO_TYPES = frozenset({".mp4", ".avi", ".mov", ".mj2", ".mkv", ".seq"})
LABEL_TYPES = frozenset({".slp"})
RESULT_TYPES = (".slp", ".h5", ".mp4")
# Options that AutoSLEAP sets itself, or that write something other than the three results.
RESERVED = frozenset(
    [
        "data_path",
        "gui",
        "headers",
        "mask_backend",
        "model_paths",
        "output_format",
        "output_path",
        "overlay_path",
        "stream_mode",
        "stream_to_file",
        "write_interval",
    ]
)


class BatchError(ValueError):
    """Something to correct before the batch can start."""


@dataclass(eq=False)
class Task:
    """One video with one model."""

    video: Path
    model: Model
    results: tuple[Path, ...]
    options: dict[str, Any]
    exports: tuple[str, ...] = RESULT_TYPES[1:]  # what to make besides the .slp
    found: str = ""  # where results that exist already come from
    skipped: bool = False
    job: Job | None = None

    @property
    def report(self) -> dict[str, Any]:
        """The last thing the worker said about this video: its step, or what it found."""
        reports = [item for item in self._reports() if item["video"] == str(self.video)]
        return reports[-1] if reports else {}

    @property
    def outcome(self) -> tuple[State, str]:
        """What became of this video, and the reason if it failed."""
        if self.skipped:
            return State.SKIPPED, ""
        if not self.job:
            return State.WAITING, ""
        ended, job_state = self.job.ended.is_set(), self.job.state
        report = self.report
        state = State(report["state"]) if report else State.WAITING
        if state in (State.FINISHED, State.FAILED):
            return state, report["reason"]
        if not ended:
            return state, ""
        if job_state is State.CANCELLED:
            return job_state, ""
        reason = self.job.reason or "The program ended without a result"
        return State.FAILED, reason if report else f"Not started: {reason}"

    def _reports(self) -> list[dict[str, Any]]:
        return list(self.job.results) if self.job else []


def find_videos(paths: Iterable[Path]) -> list[Path]:
    """The videos themselves, and those directly inside a folder."""
    found = []
    for path in (Path(item).expanduser().absolute() for item in paths):
        if path.is_dir():
            inside = sorted(file for file in path.iterdir() if _is_video(file))
            if not inside:
                raise BatchError(f"There are no videos in {path}")
            found += inside
        elif not path.is_file():
            raise BatchError(f"{path} doesn't exist")
        elif path.suffix.lower() in LABEL_TYPES:
            raise BatchError(f"{path} is a SLEAP file, not a video")
        else:
            found.append(path)
    unique = {os.path.normcase(path.resolve()): path for path in reversed(found)}
    return list(reversed(unique.values()))


def plan(
    videos: Sequence[Path],
    models: Sequence[Model],
    options: Mapping[str, Any],
    exports: Iterable[str] = RESULT_TYPES[1:],
) -> list[Task]:
    """Every video with every model, and what is known about results that exist already.

    The options win over the default options of a model. The .slp is always made, `exports` are
    the other files to make.
    """
    if not videos or not models:
        raise BatchError("Choose at least one video and one model")
    if wrong := sorted(RESERVED & options.keys()):
        raise BatchError(f"AutoSLEAP sets this itself in a batch: {', '.join(wrong)}")
    tasks = []
    for model in models:
        if model.problem:
            raise ModelError(f"{model.name}: {model.problem}")
        chosen = {key: value for key, value in model.options.items() if key not in RESERVED}
        for video in videos:
            results = _result_files(video, model.name, videos)
            task = Task(video, model, results, chosen | dict(options), tuple(exports))
            task.found = _origin(task)
            tasks.append(task)
    names = [os.path.normcase(task.results[0]) for task in tasks]
    for task, name in zip(tasks, names, strict=True):
        if names.count(name) > 1:
            raise BatchError(f"Two results would both be called {task.results[0].name}")
    return tasks


def start(
    tasks: Sequence[Task], library: Library, runner: JobRunner, replace: bool | None = None
) -> list[Job]:
    """Add one job for each model. With `replace` False, videos that have results are skipped."""
    found = [task for task in tasks if task.found]
    if found and replace is None:
        raise BatchError("Choose whether to skip or replace the results that exist already")
    for task in found:
        task.skipped = not replace
    jobs = []
    todo = [task for task in tasks if not task.skipped]
    for name in dict.fromkeys(task.model.name for task in todo):
        jobs.append(_add_job([task for task in todo if task.model.name == name], library, runner))
    return jobs


def predict_arguments(options: Mapping[str, Any]) -> list[str]:
    """The options as `sleap predict` takes them."""
    # Passed even if equal to the default. A switch that is off is left out: most have no off flag.
    given = [name for name, value in options.items() if value is not False]
    return load_commands()["predict"].arguments(options, explicit=given)[2:]


def _add_job(tasks: Sequence[Task], library: Library, runner: JobRunner) -> Job:
    hidden = f".autosleap-{uuid.uuid4().hex[:8]}"  # short, because Windows limits paths
    work = []
    for task in tasks:
        # Beside the final place, so moving a result there takes no time and can't stop halfway.
        temporary = task.results[0].parent / hidden / task.results[0].name
        values = task.options | {
            "data_path": str(task.video),
            "model_paths": [str(folder) for folder in library.folders(task.model)],
            "output_path": str(temporary),
            "gui": True,
        }
        work.append(
            {
                "video": str(task.video),
                "arguments": predict_arguments(values),
                "temporary": str(temporary.parent),
                "results": [str(path) for path in task.results],
                "exports": task.exports,
                "all_frames": not task.options.get("frames"),
                "record": _record(task),
                "replace": bool(task.found),  # the person was asked about these
            }
        )
    job = Job(
        [sys.executable, "-m", "autosleap.worker"],
        input=json.dumps(work),
        temporary=sorted({Path(item["temporary"]) for item in work}),
    )
    for task in tasks:
        task.job = job
    return runner.add(job)


def _is_video(file: Path) -> bool:
    # macOS keeps hidden files such as ._a.mp4 on drives that it shares with Windows.
    is_type = file.suffix.lower() in VIDEO_TYPES
    return is_type and not file.name.startswith(".") and file.is_file()


def _result_files(video: Path, model: str, videos: Sequence[Path]) -> tuple[Path, ...]:
    """In `tracked` beside the video. The file type is in the name only if names clash."""
    # The videos in the folder count too, or the name would depend on what else is in the batch.
    nearby = {file.name for file in video.parent.iterdir() if _is_video(file)}
    nearby |= {other.name for other in videos if other.parent == video.parent}
    clash = any(
        Path(name).stem.casefold() == video.stem.casefold() for name in nearby - {video.name}
    )
    name = f"{video.name if clash else video.stem}.{model}"
    return tuple(video.parent / "tracked" / f"{name}{suffix}" for suffix in RESULT_TYPES)


def _record(task: Task) -> dict[str, Any]:
    """Kept in the result, to tell later where it came from."""
    record = {
        "video": task.video.name,
        "model": task.model.name,
        "fingerprint": task.model.fingerprint,
        "options": task.options,
    }
    return json.loads(json.dumps(record))


def _origin(task: Task) -> str:
    """Where the results that exist come from. Empty if there are none."""
    if not any(path.exists() for path in task.results):
        return ""
    old, new = read_record(task.results[0]), _record(task)
    if not old:
        return "from an unknown model"
    if old["fingerprint"] != new["fingerprint"]:
        return f"from another model, then called {old['model']}"
    if old["video"] != new["video"]:
        return f"from another video, {old['video']}"
    return "from this model" + ("" if old["options"] == new["options"] else " with other options")


def read_record(result: Path) -> dict[str, Any] | None:
    """What AutoSLEAP wrote about a result, or None if it is not from AutoSLEAP."""
    import h5py

    try:
        with h5py.File(result) as file:
            record = json.loads(file.attrs["autosleap"])
        return record if record.keys() >= {"video", "model", "fingerprint", "options"} else None
    except (OSError, KeyError, ValueError, AttributeError):
        return None
