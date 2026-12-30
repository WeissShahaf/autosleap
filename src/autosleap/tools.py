"""What a command from Tools needs before it can run, and where its results go."""

import shlex
import shutil
import subprocess
import sys
import uuid
from collections.abc import Collection, Mapping
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import yaml

from autosleap.commands import URL, Command, Field
from autosleap.jobs import Job

# SLEAP takes these inputs in two ways, so it doesn't mark them as required itself.
INPUTS = frozenset({"input_opt", "path_opt", "slp_path", "input_files", "data_path", "model_paths"})
OUTPUTS = ("output_path", "output_dir", "output", "output_file")
MORE_OUTPUTS = ("save_metrics", "output_transforms_path", "stream_to_file", "video_dir")
# With one of these, the command only shows something.
ONLY_SHOWS = ("dry_run", "dry_run_frame", "show_yaml", "list_colors", "list_palettes")
# How SLEAP names a result when no output is given. AutoSLEAP asks for the folder.
ENDINGS = {
    "apply-crops": ".cropped.slp",
    "config": "_config.yaml",
    "download": "",
    "export-model": ".export",
    "fix": ".fixed.slp",
    "predict": ".predictions.slp",
    "reencode": ".reencoded.mp4",
    "render": ".viz.mp4",
    "track": ".predictions.slp",
    "train": "",
    "transform": ".transformed",
    "trim": ".trim",
}
# These write exactly the file that is given, so a job without that file has failed.
EXACT = frozenset(
    ["embed", "fix", "merge", "reencode", "render", "split", "track", "trim", "unembed", "unsplit"]
)
# Shown in the form already, where they can be changed.
START_VALUES: dict[str, dict[str, Any]] = {"predict": {"gui": True}, "config": {"auto": True}}
MAC_ONLY_ONNX = "Not on a Mac: TensorRT needs an NVIDIA graphics card."


def label(field: Field) -> str:
    """The name of a field, as people read it."""
    long = [flag for flag in field.flags if flag.startswith("--")]
    text = (long[0] if long else field.name).strip("-").replace("-", " ").replace("_", " ")
    return text[:1].upper() + text[1:]


def is_needed(command: Command, field: Field, values: Mapping[str, Any]) -> bool:
    """Whether the command can't run without this field."""
    if field.required:
        return True
    if any(values.get(name) for name in ("list_colors", "list_palettes")):
        return False
    if command.name == "render" and values.get("images_path"):
        return False
    if field.name == "model_paths" and values.get("mask_backend"):
        return False
    return field.name in INPUTS or (command.name, field.name) == ("train", "config")


def missing(command: Command, values: Mapping[str, Any]) -> list[str]:
    """The names of the fields that still have to be filled in."""
    return [
        label(field)
        for field in command.fields
        if is_needed(command, field, values) and values.get(field.name) in (None, "", [], ())
    ]


def asks_questions(command: Command, values: Mapping[str, Any]) -> bool:
    """Whether the command needs a terminal, because it asks questions while it runs."""
    return command.name == "config" and not any(values.get(name) for name in ("auto", "show_yaml"))


def needs_folder(command: Command, values: Mapping[str, Any]) -> bool:
    """Whether the command writes something and nobody said where."""
    if command.name not in ENDINGS or any(values.get(name) for name in ONLY_SHOWS):
        return False
    if command.name == "train":
        return not _training_folder(values)
    return not any(values.get(name) for name in (*OUTPUTS, "stream_to_file"))


def result_name(command: Command, values: Mapping[str, Any]) -> str:
    """How the result will be called in the folder. Empty if SLEAP names it."""
    ending = ENDINGS[command.name]
    if command.name == "download":
        return Path(urlsplit(str(values.get("url", ""))).path).name or "download"
    if not ending:
        return ""
    names = ("model_paths", *sorted(INPUTS), "images_path")
    given = next((values[name] for name in names if values.get(name)), "result")
    if command.name in ("predict", "track"):
        given = values["data_path"]
    first = str(given[0] if isinstance(given, (list, tuple)) else given)
    path = Path(urlsplit(first).path if URL.match(first) else first)
    if command.name in ("transform", "trim"):
        ending += ".slp" if path.suffix.lower() == ".slp" else ".mp4"
    if command.name == "render" and any(
        values.get(name) is not None for name in ("lf_ind", "frame_idx")
    ):
        ending = ".frame.png"
    stem = path.name if command.name == "export-model" else path.stem.removesuffix(".pkg")
    return stem + ending


def in_folder(command: Command, values: Mapping[str, Any], folder: Path) -> dict[str, Any]:
    """The values, with the result in this folder."""
    if command.name == "train":
        # In quotes, because SLEAP reads this as Hydra's own small language.
        path = folder.absolute().as_posix().replace("'", "\\'")
        more = f"trainer_config.ckpt_dir='{path}'"
        return dict(values) | {"overrides": [*(values.get("overrides") or []), more]}
    field = next(field.name for field in command.fields if field.name in OUTPUTS)
    return dict(values) | {field: str(folder / result_name(command, values))}


def written(command: Command, values: Mapping[str, Any]) -> list[Path]:
    """The files and folders that the values name as output."""
    if any(values.get(name) for name in ONLY_SHOWS):
        return []
    names = [*OUTPUTS, *MORE_OUTPUTS]
    names += ["overlay_path"] if command.name == "predict" else []  # elsewhere it is an input
    given = [str(values[name]) for name in names if values.get(name)]
    paths = [Path(item).expanduser() for item in given if not URL.match(item) and item != "auto"]
    if command.name == "download":
        return [path / result_name(command, values) if path.is_dir() else path for path in paths]
    return paths


def replaced(
    command: Command, values: Mapping[str, Any], planned: Collection[Path] = ()
) -> list[Path]:
    """Files that the command may replace. `planned` are those that other jobs still make."""
    inputs = {Path(str(item)) for name in INPUTS for item in _as_list(values.get(name))}
    found: dict[Path, None] = {}
    for path in written(command, values):
        if path in planned:
            found[path] = None
        if path.is_dir():
            if any(path.iterdir()):
                found[path] = None
        elif path.parent.is_dir():
            if path.exists():
                found[path] = None
            # Some commands write more files, with the same name and another ending.
            beside = (item for item in path.parent.iterdir() if _belongs(item.name, path.stem))
            found |= dict.fromkeys(sorted(item for item in beside if item not in inputs))
    return list(found)


def may_replace(command: Command, values: Mapping[str, Any]) -> dict[str, Any]:
    """The values after a yes to replacing files. Some commands have to be told."""
    can_be_told = any(field.name == "overwrite" for field in command.fields)
    return dict(values) | ({"overwrite": True} if can_be_told else {})


def make_job(command: Command, values: Mapping[str, Any]) -> Job:
    """The job for these values. Ask about `replaced` files before this."""
    writes = written(command, values)
    # SLEAP adds the ending itself if there is none, except for the folder that `split` makes.
    checked = command.name in EXACT and writes and (command.name == "split" or writes[0].suffix)
    folder = Path(str(values["config"])).absolute().parent if command.name == "train" else None
    return Job(
        command.arguments(values),
        outputs=writes[:1] if checked else [],
        writes=writes,
        secrets=command.secrets(values),
        folder=folder,  # paths inside a settings file can be relative
    )


def unavailable(command: Command, field: Field) -> tuple[frozenset[str], str]:
    """Choices that this computer doesn't have, and the reason."""
    if sys.platform != "darwin":
        return frozenset(), ""
    if (command.name, field.name) in (("export-model", "fmt"), ("predict", "runtime")):
        return frozenset({"tensorrt", "both"}), MAC_ONLY_ONNX
    if (command.name, field.name) == ("export-model", "precision"):
        return frozenset(field.choices), MAC_ONLY_ONNX
    return frozenset(), ""


def open_apart(arguments: list[str], logs: Path) -> str:
    """Start a program with a window of its own, which stays open when AutoSLEAP closes.

    Returns the reason if it ends with an error within a few seconds, else nothing.
    """
    logs.mkdir(parents=True, exist_ok=True)
    log = logs / f"{arguments[1]}-{uuid.uuid4().hex[:8]}.log"
    flags = 0
    if sys.platform == "win32":
        flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
    with log.open("w", encoding="utf-8") as file:
        process = subprocess.Popen(
            [_program(arguments[0]), *arguments[1:]],
            stdin=subprocess.DEVNULL,
            stdout=file,
            stderr=subprocess.STDOUT,
            creationflags=flags,
            start_new_session=sys.platform != "win32",
        )
    try:
        code = process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        return ""
    lines = log.read_text(encoding="utf-8", errors="replace").split("\n")
    reason = next((line.strip() for line in reversed(lines) if line.strip()), "")
    return (reason or f"It stopped with exit code {code}") if code else ""


def open_terminal(arguments: list[str], folder: Path) -> None:
    """Run a command that asks questions in a terminal window."""
    command = [_program(arguments[0]), *arguments[1:]]
    if sys.platform == "win32":
        subprocess.Popen(command, cwd=folder, creationflags=subprocess.CREATE_NEW_CONSOLE)
        return
    text = f"cd {shlex.quote(str(folder))} && {shlex.join(command)}"
    if sys.platform == "darwin":
        escaped = text.replace("\\", "\\\\").replace('"', '\\"')
        script = f'tell application "Terminal"\nactivate\ndo script "{escaped}"\nend tell'
        subprocess.run(["osascript", "-e", script], check=True, capture_output=True)
        return
    terminal = shutil.which("x-terminal-emulator")
    if not terminal:
        raise OSError(f"No terminal was found. Run this in one yourself: {text}")
    subprocess.Popen([terminal, "-e", *command], cwd=folder, start_new_session=True)


def _program(name: str) -> str:
    # Only this environment's SLEAP, as in jobs.py.
    program = shutil.which(name, path=str(Path(sys.executable).parent))
    if not program:
        raise OSError(f"{name} is not installed")
    return program


def _training_folder(values: Mapping[str, Any]) -> bool:
    """Whether the overrides or the settings file say where the new model goes."""
    if any("trainer_config.ckpt_dir=" in str(item) for item in values.get("overrides") or []):
        return True
    try:
        config = yaml.safe_load(Path(str(values.get("config"))).read_text(encoding="utf-8"))
        return Path(config["trainer_config"]["ckpt_dir"]).is_absolute()
    except (OSError, ValueError, KeyError, TypeError, yaml.YAMLError):
        return False


def _belongs(name: str, stem: str) -> bool:
    return name.startswith((f"{stem}.", f"{stem}_"))


def _as_list(value: Any) -> list[Any]:
    if value in (None, ""):
        return []
    return list(value) if isinstance(value, (list, tuple)) else [value]
