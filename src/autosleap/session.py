"""What the window shows. There is one for the whole app, so every tab shows the same."""

import base64
import io
import json
import subprocess
import sys
from collections import defaultdict
from collections.abc import Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from importlib.metadata import version
from pathlib import Path
from typing import Any

from autosleap.batch import RESULT_TYPES, BatchError, Task, find_videos, plan, start
from autosleap.cli import read_settings, write_settings
from autosleap.commands import Command, load_commands
from autosleap.jobs import Job, JobRunner, State, data_folder
from autosleap.library import Format, Library, Model, ModelError, read_part
from autosleap.tools import START_VALUES

PICTURE_FRAME = 100  # the first frames of a video are often empty
PICTURE_SIZE = 640


@dataclass(frozen=True)
class Details:
    """What a video looks like. Without frames if it can't be read."""

    frames: int = 0
    fps: float = 0.0
    width: int = 0
    height: int = 0
    picture: str = ""  # as a data URL


@dataclass(frozen=True)
class Saved:
    """The results of a run: names and sizes, and a frame of the video with the poses."""

    files: list[tuple[str, int]]
    picture: Details


class Session:
    """The videos, models and options that are chosen, and the batch that runs."""

    def __init__(self, data: Path | None = None) -> None:
        self.data = data or data_folder()
        self.file = self.data / "settings.json"
        self.settings = read_settings(self.file)
        self.runner = JobRunner(self.data)
        # Adding and converting takes seconds, so it doesn't wait for a batch that takes hours.
        self.helper = JobRunner(self.data)
        self.model_work = ""  # what goes on with a model right now
        self.models_read = False
        self.sizes: dict[str, list[int]] = {}  # bytes of weights of each part of a model
        self.compared: dict[str, str] = {}
        self.commands: dict[str, Command] = {}  # empty until they are read
        self.tool_values = defaultdict(dict, {k: dict(v) for k, v in START_VALUES.items()})
        self.tool_jobs: dict[str, Job] = {}  # the last one of each command
        self.tasks: list[Task] = []
        self.models: list[Model] = []
        self.details: dict[Path, Details] = {}
        self._saved: dict[Task, Saved | None] = {}
        self.selected: tuple[Path, str] | None = None
        self.starting = False
        self.changes = 0  # goes up when a tab has to draw its lists again
        self.hardware = ""
        self._reader = ThreadPoolExecutor(1, thread_name_prefix="autosleap-reader")
        self.videos = self._saved_videos("listed")
        self.ticked = self._saved_videos("videos")
        self.videos += [video for video in self.ticked if video not in self.videos]
        self._reader.submit(self._read_hardware)
        self._reader.submit(self.read_models)
        self._read_details(self.videos)
        self._reader.submit(self._read_commands)

    @property
    def library(self) -> Library:
        """The library that is chosen in the settings."""
        folder = self.settings.get("library")
        return Library(Path(folder) if isinstance(folder, str) and folder else None)

    @property
    def options(self) -> dict[str, Any]:
        """The options for SLEAP that were set. What isn't here is left to the model."""
        options = self.settings.get("options")
        return options if isinstance(options, dict) else {}

    @property
    def exports(self) -> list[str]:
        """The files to make besides the .slp."""
        chosen = self.settings.get("exports")
        if not isinstance(chosen, list):
            return list(RESULT_TYPES[1:])
        return [kind for kind in RESULT_TYPES[1:] if kind in chosen]

    @property
    def usable(self) -> list[Model]:
        """The models that can run."""
        return [model for model in self.models if not model.problem]

    @property
    def chosen(self) -> list[Model]:
        """The models that are ticked."""
        names = self._saved_list("models")
        return [model for model in self.usable if model.name in names]

    @property
    def busy(self) -> bool:
        """Whether a batch runs or is about to."""
        return self.starting or any(task.job and not task.job.ended.is_set() for task in self.tasks)

    def add_videos(self, paths: Iterable[Path]) -> None:
        """Put videos, or those in a folder, in the list and tick them."""
        found = find_videos(paths)
        self.videos += [video for video in found if video not in self.videos]
        self.ticked += [video for video in found if video not in self.ticked]
        self._read_details(found)
        self._save_videos()

    def tick_video(self, video: Path, on: bool) -> None:
        """Choose a video for the next run, or not."""
        self.ticked = [item for item in self.videos if (on if item == video else self._on(item))]
        self._save_videos()

    def forget_videos(self) -> None:
        """Take the videos that aren't ticked out of the list. The files stay."""
        self.videos = [video for video in self.videos if self._on(video)]
        self._save_videos()

    def tick_model(self, name: str, on: bool) -> None:
        """Choose a model for the next run, or not."""
        names = [item for item in self._saved_list("models") if item != name]
        self.save(models=[*names, name] if on else names)

    def set_option(self, name: str, value: Any) -> None:
        """Set an option for SLEAP. None leaves it to the model."""
        options = {key: item for key, item in self.options.items() if key != name}
        self.save(options=options if value is None else options | {name: value})

    def save(self, **settings: Any) -> None:
        """Remember settings, also for `autosleap run`."""
        self.settings |= settings
        # What `autosleap run` saved in the meantime stays, unless it was changed here.
        write_settings(self.file, read_settings(self.file) | self.settings)
        self.changes += 1

    def read_models(self) -> None:
        """Look at the library again. Slow, so not for the thread that draws the window."""
        try:
            models = self.library.models()
            self.sizes = {model.name: self.library.part_sizes(model) for model in models}
            self.models = models
        finally:
            self.models_read = True
            self.changes += 1

    def work_on_models(self, title: str, what: str, **more: Any) -> None:
        """Add, convert or compare, and wait for it."""
        if self.model_work:
            raise ModelError(f"{self.model_work} a model already. Try again in a moment.")
        self.model_work = title
        try:
            folders = [Path(folder) for folder in more.get("folders", ())]
            if folders and all(read_part(item).format is not Format.OLD_UNET for item in folders):
                self.library.add(folders, more["name"])  # only a copy, so it is quick
            else:
                result = self._help({"do": what, "library": str(self.library.folder)} | more)
                if what == "compare":
                    self.compared[more["second"]] = _describe(result, Path(more["video"]))
            self.read_models()
        finally:
            self.model_work = ""

    def change_model(self, name: str, **what: Any) -> None:
        """Save other notes or default options."""
        self.library.change(name, **what)
        self.read_models()

    def remove_model(self, name: str) -> None:
        """Delete the library's copy, unless a run needs it. Ask the person before calling this."""
        going = (State.WAITING, State.RUNNING)
        if self.starting or any(
            task.model.name == name and task.outcome[0] in going for task in self.tasks
        ):
            raise ModelError(f"{name} is in use. Wait for the batch, or cancel it.")
        self.library.remove(name)
        self.compared.pop(name, None)
        self.read_models()

    def move_library(self, folder: Path | None) -> None:
        """Use another library folder, or the usual one. No model is moved."""
        if folder and folder.exists() and not folder.is_dir():
            raise ModelError(f"{folder} is not a folder")
        self.save(library=str(folder.absolute()) if folder else None)
        self.compared.clear()
        self.read_models()

    def plan(self) -> list[Task]:
        """The runs for what is ticked. Slow, because it looks at the results that exist."""
        gone = [video.name for video in self.ticked if not video.is_file()]
        if gone:
            raise BatchError(f"Not found any more: {', '.join(gone)}")
        return plan(self.ticked, self.chosen, self.options, self.exports)

    def start(self, tasks: Sequence[Task], replace: bool | None) -> None:
        """Run these tasks. The window then shows them instead of the ones before."""
        start(tasks, self.library, self.runner, replace)
        new = {(task.video, task.model.name) for task in tasks}
        others = [task for task in self.tasks if (task.video, task.model.name) not in new]
        self.tasks = [*others, *tasks]
        self.changes += 1

    def cancel(self) -> None:
        """Stop this batch. Jobs from Tools stay in the queue."""
        jobs = {id(task.job): task.job for task in self.tasks if task.job}
        # The waiting ones first, or the next would start when the running one stops.
        for job in sorted(jobs.values(), key=lambda job: job.state is State.RUNNING):
            self.runner.cancel(job)

    def task(self, video: Path, model: str) -> Task | None:
        """The last run of this video with this model."""
        for task in self.tasks:
            if task.video == video and task.model.name == model:
                return task
        return None

    def saved(self, task: Task) -> Saved | None:
        """What a run saved. None until it is looked up, because a network drive can hang."""
        if task.outcome[0] not in (State.FINISHED, State.SKIPPED):
            return None
        if task not in self._saved:
            self._saved[task] = None
            self._reader.submit(self._read_saved, task)
        return self._saved[task]

    def read_picture(self, path: Path) -> Details:
        """What a video looks like, from the file itself."""
        import sleap_io
        from PIL import Image

        try:
            video = sleap_io.load_video(path)
            try:
                frames, height, width, _ = video.shape
                picture = Image.fromarray(video[min(PICTURE_FRAME, frames - 1)].squeeze())
            finally:
                video.close()  # Windows can't replace a file that is open
            picture.thumbnail((PICTURE_SIZE, PICTURE_SIZE))
            file = io.BytesIO()
            picture.convert("RGB").save(file, "JPEG", quality=80)
        except Exception:  # noqa: BLE001 - whatever is wrong, the run itself gives the reason
            return Details()
        url = f"data:image/jpeg;base64,{base64.b64encode(file.getvalue()).decode()}"
        return Details(frames, float(video.fps or 0), width, height, url)

    def close(self) -> None:
        """Stop everything."""
        self._reader.shutdown(wait=False, cancel_futures=True)
        self.helper.close()
        self.runner.close()

    def _help(self, work: dict[str, Any]) -> dict[str, Any]:
        """Let another program do what needs PyTorch, so its memory is free again afterwards."""
        arguments = [sys.executable, "-m", "autosleap.convert"]
        job = self.helper.add(Job(arguments, input=json.dumps(work)))
        job.ended.wait()
        if job.state is not State.FINISHED:
            raise ModelError(job.reason or "Stopped before it was ready")
        return job.results[-1]

    def _on(self, video: Path) -> bool:
        return video in self.ticked

    def _saved_list(self, name: str) -> list[str]:
        saved = self.settings.get(name)
        return [item for item in saved if isinstance(item, str)] if isinstance(saved, list) else []

    def _saved_videos(self, name: str) -> list[Path]:
        """Saved videos, and those in saved folders. A file that is gone stays in the list."""
        found = []
        for path in map(Path, self._saved_list(name)):
            try:
                found += find_videos([path])
            except (BatchError, OSError):
                found += [] if path.is_dir() else [path]
        return list(dict.fromkeys(found))

    def _save_videos(self) -> None:
        self.save(listed=[str(item) for item in self.videos], videos=[str(v) for v in self.ticked])

    def _read_details(self, videos: Iterable[Path]) -> None:
        for video in videos:
            self._reader.submit(self._read_one, video)

    def _read_one(self, video: Path) -> None:
        self.details[video] = self.read_picture(video)
        self.changes += 1

    def _read_saved(self, task: Task) -> None:
        files = [(path.name, path.stat().st_size) for path in task.results if path.exists()]
        movie = task.results[-1]
        picture = self.read_picture(movie) if movie.name in dict(files) else Details()
        self._saved[task] = Saved(files, picture)

    def _read_commands(self) -> None:
        self.commands = load_commands()  # slow the first time, so not when Start is pressed
        self.changes += 1

    def _read_hardware(self) -> None:
        self.hardware = find_hardware()
        self.changes += 1


def find_hardware() -> str:
    """What SLEAP can run on. PyTorch isn't asked, because it would take graphics memory."""
    if sys.platform == "darwin":
        return "Apple graphics"
    if "+cu" in version("torch"):
        try:
            done = subprocess.run(
                ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
                check=True,
                capture_output=True,
                text=True,
                timeout=20,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if names := done.stdout.strip().splitlines():
                return ", ".join(names)
        except (OSError, subprocess.SubprocessError):
            pass
    return "CPU only"


def _describe(result: dict[str, Any], video: Path) -> str:
    far = result["largest_difference"]
    pixels = "0" if not far else "less than 0.001" if far < 0.001 else f"{far:.3g}"
    return (
        f"Compared on {result['frames']} frames of {video.name}. "
        f"The largest difference between the two versions is {pixels} pixels."
    )
