"""The `autosleap` command: open the window, or run a batch without it."""

import argparse
import json
import os
import subprocess
import sys
import uuid
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import click

from autosleap.batch import (
    RESULT_TYPES,
    BatchError,
    Task,
    find_videos,
    plan,
    predict_arguments,
    start,
)
from autosleap.jobs import JobRunner, State, data_folder
from autosleap.library import Library, ModelError

HELP = """\
Predict, export and render videos with models from your library.

What you leave out is taken from your last run. Options for SLEAP go after two dashes:
  autosleap run videos -m fly --skip -- --tracking --peak_threshold 0.3
All of them: sleap predict --help
"""


def main(arguments: Sequence[str] | None = None) -> int:
    """Run the command and return its exit code."""
    typed = list(sys.argv[1:] if arguments is None else arguments)
    if not typed:
        from autosleap.window import open_window

        return open_window()
    options = None
    if "--" in typed:
        cut = typed.index("--")
        typed, options = typed[:cut], typed[cut + 1 :]
    chosen = _parser().parse_args(typed)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")  # a name that this terminal can't show
    try:
        return run(chosen, options)
    except (BatchError, ModelError) as error:
        print(error, file=sys.stderr)
    except click.ClickException as error:
        print(error.format_message(), file=sys.stderr)
    return 2


def run(chosen: argparse.Namespace, options: Sequence[str] | None) -> int:
    """Start the batch and wait for it."""
    file = data_folder() / "settings.json"
    settings = read_settings(file)
    if chosen.videos:
        settings["videos"] = [str(Path(path).expanduser().absolute()) for path in chosen.videos]
    if chosen.model:
        settings["models"] = list(dict.fromkeys(chosen.model))
    if chosen.library:
        settings["library"] = str(chosen.library.expanduser().absolute())
    if options is not None:
        settings["options"] = read_options(options)

    library = Library(Path(settings["library"]) if settings.get("library") else None)
    models = [library.get(name) for name in settings.get("models", [])]
    videos = find_videos(settings.get("videos", []))
    exports = settings.get("exports", RESULT_TYPES[1:])
    tasks = plan(videos, models, settings.get("options", {}), exports)
    _show(tasks, library)
    if any(task.found for task in tasks) and chosen.replace is None:
        raise BatchError("Add --skip to keep these results, or --replace to make new ones")
    write_settings(file, settings)
    return _follow(tasks, library, chosen.replace)


def read_options(arguments: Sequence[str]) -> dict[str, Any]:
    """The options of `sleap predict` that were typed, checked by SLEAP itself."""
    from sleap.cli import cli

    if arguments and not arguments[0].startswith("-"):
        raise BatchError(f"Expected an option after the two dashes, not {arguments[0]}")
    # SLEAP insists on a video. This stands in for it, unless one was typed.
    stand_in = ["--data_path", ""]
    context = cli.commands["predict"].make_context("autosleap run", [*stand_in, *arguments])
    typed = click.core.ParameterSource.COMMANDLINE
    return {
        name: value
        for name, value in context.params.items()
        if context.get_parameter_source(name) is typed and value != ""
    }


def read_settings(file: Path) -> dict[str, Any]:
    """The settings of the last run, or nothing if there are none that can be read."""
    try:
        settings = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return settings if isinstance(settings, dict) else {}


def write_settings(file: Path, settings: dict[str, Any]) -> None:
    """Remember the settings for the next run."""
    file.parent.mkdir(parents=True, exist_ok=True)
    temporary = file.with_name(f"{file.name}.{uuid.uuid4().hex}")
    temporary.write_text(json.dumps(settings, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(temporary, file)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="autosleap",
        description="Run SLEAP over many videos. Without a command, the window opens.",
    )
    commands = parser.add_subparsers(required=True, metavar="run")
    command = commands.add_parser(
        "run",
        help="run a batch without the window",
        description=HELP,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    command.add_argument("videos", nargs="*", metavar="VIDEO", help="a video, or a folder of them")
    command.add_argument(
        "-m", "--model", action="append", help="name in the library; repeat it for more models"
    )
    command.add_argument("--library", type=Path, help="folder with your models")
    existing = command.add_mutually_exclusive_group()
    existing.add_argument(
        "--skip", dest="replace", action="store_false", default=None, help="keep existing results"
    )
    existing.add_argument(
        "--replace", action="store_true", default=None, help="replace existing results"
    )
    return parser


def _show(tasks: Sequence[Task], library: Library) -> None:
    print(f"Models from {library.folder}")
    for name, options in {task.model.name: task.options for task in tasks}.items():
        print(
            f"  {name}: {subprocess.list2cmdline(predict_arguments(options)) or 'default options'}"
        )
    for task in tasks:
        note = f" (has results {task.found})" if task.found else ""
        print(f"  {task.video} with {task.model.name}{note}")


def _follow(tasks: Sequence[Task], library: Library, replace: bool | None) -> int:
    """Print the outcome of each video as soon as it is known."""
    runner = JobRunner()
    try:
        jobs = start(tasks, library, runner, replace)
        waiting = list(tasks)
        while waiting:
            for task in list(waiting):
                state, reason = task.outcome
                if state not in (State.WAITING, State.RUNNING):
                    waiting.remove(task)
                    name = f"{task.video.name} with {task.model.name}"
                    print(f"{state}: {name}{f': {reason}' if reason else ''}", flush=True)
            for job in jobs:
                if not job.ended.is_set():
                    job.ended.wait(0.2)
                    break
    except KeyboardInterrupt:
        print("Cancelled", file=sys.stderr)
        return 130
    finally:
        runner.close()
    for job in jobs:
        print(f"Log: {job.log}")
    good = (State.FINISHED, State.SKIPPED)
    return 0 if all(task.outcome[0] in good for task in tasks) else 1
