"""The model library: AutoSLEAP's own copies of your SLEAP models."""

import hashlib
import json
import os
import re
import shutil
import unicodedata
import uuid
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field, replace
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

import yaml

from autosleap.jobs import data_folder

DETAILS = "model.json"
# These work alone. The others need a centroid model that finds the animals first.
SINGLE_TYPES = frozenset({"single_instance", "bottomup", "multi_class_bottomup"})
PAIRED_TYPES = {"centered_instance": "topdown", "multi_class_topdown": "multi_class_topdown"}
OLD_TYPE_NAMES = {"multi_instance": "bottomup"}
# Names that Windows keeps for devices, with or without a file type behind them.
RESERVED = re.compile(r"(con|prn|aux|nul|com[0-9]|lpt[0-9])(\..*)?", re.IGNORECASE)
LONGEST_NAME = 80


class ModelError(ValueError):
    """A model or name that can't be used, with the reason in plain words."""


class Format(StrEnum):
    """How SLEAP saved the model."""

    NEW = "new"
    OLD_UNET = "old_unet"
    OLD_OTHER = "old_other"


# The files SLEAP needs to run a model: the settings, then the weights.
FILES = {
    Format.NEW: ("training_config.yaml", "best.ckpt"),
    Format.OLD_UNET: ("training_config.json", "best_model.h5"),
    Format.OLD_OTHER: ("training_config.json", "best_model.h5"),
}


@dataclass(frozen=True)
class Part:
    """One model folder as SLEAP saved it."""

    folder: Path
    type: str
    format: Format
    backbone: str
    keypoints: tuple[str, ...]

    @property
    def files(self) -> tuple[Path, ...]:
        """The files SLEAP needs."""
        return tuple(self.folder / name for name in FILES[self.format])


@dataclass(frozen=True)
class Model:
    """One entry of the library. A top-down model has two parts."""

    name: str
    type: str
    format: Format
    keypoints: tuple[str, ...]
    parts: tuple[str, ...]  # folders inside the entry
    fingerprint: str  # of the weights
    original: tuple[str, ...]
    added: str
    options: dict[str, Any] = field(default_factory=dict)
    notes: str = ""
    converted_from: str = ""  # name of the old model
    problem: str = ""  # why it can't run, if it can't


class Library:
    """A folder with one folder for each model."""

    def __init__(self, folder: Path | None = None) -> None:
        self.folder = (folder or data_folder() / "models").expanduser().absolute()

    def models(self) -> list[Model]:
        """All models by name. A damaged one is listed with its problem."""
        found = self.folder.glob(f"*/{DETAILS}")
        folders = (path.parent for path in found if not path.parent.name.startswith("."))
        return [self._read(path) for path in sorted(folders, key=lambda path: path.name.casefold())]

    def get(self, name: str) -> Model:
        """One model by its name."""
        for model in self.models():
            if model.name == name:
                return model
        raise ModelError(f"There is no model called {name}")

    def folders(self, model: Model) -> list[Path]:
        """The folders to give to SLEAP."""
        return [self.folder / model.name / part for part in model.parts]

    def size(self, model: Model) -> int:
        """Bytes on disk."""
        files = (self.folder / model.name).rglob("*")
        return sum(file.stat().st_size for file in files if file.is_file())

    def part_sizes(self, model: Model) -> list[int]:
        """Bytes of the weights of each part. Empty for a damaged model."""
        try:
            return [read_part(folder).files[1].stat().st_size for folder in self.folders(model)]
        except (OSError, ModelError):
            return []

    def same_weights(self, fingerprint: str) -> list[str]:
        """Names of the models that have these weights already."""
        return [model.name for model in self.models() if model.fingerprint == fingerprint]

    def add(
        self,
        folders: Sequence[Path],
        name: str,
        options: dict[str, Any] | None = None,
        notes: str = "",
        converted_from: str = "",
        original: Sequence[str] = (),
    ) -> Model:
        """Copy a model into the library. The original stays as it is."""
        name = self._free_name(name)
        parts, model_type = check_parts(folders)
        for part in parts:
            if part.format is Format.OLD_UNET:
                from autosleap.convert import check_old_weights  # slow to import

                check_old_weights(part)
        model = Model(
            name=name,
            type=model_type,
            format=_common_format(parts),
            keypoints=parts[-1].keypoints,
            parts=tuple(part.type for part in parts),
            fingerprint=fingerprint(parts),
            original=tuple(original) or tuple(str(part.folder) for part in parts),
            added=datetime.now(UTC).isoformat(timespec="seconds"),
            options=options or {},
            notes=notes,
            converted_from=converted_from,
        )
        # A copy that is interrupted stays in this hidden folder and is never listed.
        copy = self.folder / f".adding-{uuid.uuid4().hex}"
        try:
            for part in parts:
                (copy / part.type).mkdir(parents=True)
                for file in part.files:
                    shutil.copyfile(file, copy / part.type / file.name)
            if fingerprint([read_part(copy / part.type) for part in parts]) != model.fingerprint:
                raise ModelError("The copy differs from the original. Try again.")
            _write(copy / DETAILS, model)
            copy.rename(self.folder / name)
        except BaseException:
            shutil.rmtree(copy, ignore_errors=True)
            raise
        return self.get(name)

    def change(
        self, name: str, options: dict[str, Any] | None = None, notes: str | None = None
    ) -> Model:
        """Save other default options or notes."""
        model = self.get(name)
        if options is not None:
            model = replace(model, options=options)
        if notes is not None:
            model = replace(model, notes=notes)
        _write(self.folder / name / DETAILS, model)
        return self.get(name)

    def remove(self, name: str) -> None:
        """Delete the library's copy for good. Ask the person before calling this."""
        model = self.get(name)
        # Renamed first, so a removal that is interrupted doesn't leave half a model in the list.
        doomed = self.folder / f".removing-{uuid.uuid4().hex}"
        (self.folder / model.name).rename(doomed)
        shutil.rmtree(doomed)

    def _free_name(self, name: str) -> str:
        name = check_name(name)
        # Windows and macOS see "Fly" and "fly" as the same folder.
        folders = self.folder.iterdir() if self.folder.exists() else ()
        if name.casefold() in (folder.name.casefold() for folder in folders):
            raise ModelError(f"The library already has a model called {name}")
        return name

    def _read(self, folder: Path) -> Model:
        try:
            details = json.loads((folder / DETAILS).read_text(encoding="utf-8"))
            lists = {key: tuple(details[key]) for key in ("keypoints", "parts", "original")}
            model = Model(**details | lists | {"format": Format(details["format"])})
        except (OSError, ValueError, TypeError, KeyError) as error:
            problem = f"{DETAILS} can't be read: {error}"
            return Model(folder.name, "", Format.NEW, (), (), "", (), "", problem=problem)
        # The folder decides the name, so a folder that was copied or renamed by hand still works.
        return replace(model, name=folder.name, problem=_problem(folder, model))


def check_name(name: str) -> str:
    """A model name that can be part of a file name on Windows, macOS and Linux."""
    name = unicodedata.normalize("NFC", name.strip())
    if not name:
        raise ModelError("Give the model a name")
    if len(name) > LONGEST_NAME:
        raise ModelError(f"The name is longer than {LONGEST_NAME} characters")
    if bad := sorted(set(re.findall(r'[<>:"/\\|?*\x00-\x1f\x7f]', name))):
        raise ModelError(f"A name can't contain {' '.join(map(repr, bad))}")
    if name.startswith(".") or name.endswith("."):
        raise ModelError("A name can't start or end with a dot")
    if RESERVED.fullmatch(name):
        raise ModelError(f"Windows doesn't allow the name {name}")
    return name


def read_part(folder: Path) -> Part:
    """Read type and keypoints from the model's own files."""
    folder = Path(folder).expanduser().absolute()
    new, old = folder / "training_config.yaml", folder / "training_config.json"
    if not new.is_file() and not old.is_file():
        raise ModelError(f"{folder} is not a SLEAP model: it has no training_config file")
    try:
        if new.is_file():
            part = _read_new(folder, yaml.safe_load(new.read_text(encoding="utf-8")))
        else:
            part = _read_old(folder, json.loads(old.read_text(encoding="utf-8")))
    except ModelError:
        raise
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, yaml.YAMLError) as error:
        raise ModelError(f"The settings in {folder} are damaged: {error}") from error
    for file in part.files:
        if not file.is_file():
            raise ModelError(f"{file.name} is missing in {folder}")
    if not part.keypoints:
        raise ModelError(f"The model in {folder} doesn't say which keypoints it has")
    return part


def check_parts(folders: Sequence[Path]) -> tuple[list[Part], str]:
    """The parts in the order SLEAP uses them, and the type they make together."""
    parts = [read_part(folder) for folder in folders]
    types = [part.type for part in parts]
    if len(parts) == 1:
        if types[0] in SINGLE_TYPES:
            return parts, types[0]
        if types[0] == "centroid":
            raise ModelError("This is a centroid model. Add its centered-instance model too.")
        if types[0] in PAIRED_TYPES:
            raise ModelError(f"This is a {types[0]} model. Add its centroid model too.")
        raise ModelError(f"AutoSLEAP can't run models of the type {types[0]} yet")
    if len(parts) != 2:
        raise ModelError("Choose one model folder, or two for a top-down model")
    parts.sort(key=lambda part: part.type != "centroid")
    first, second = parts
    if first.type != "centroid" or second.type not in PAIRED_TYPES:
        raise ModelError(
            "A top-down model needs one centroid and one centered-instance model. "
            f"These are {' and '.join(types)}."
        )
    # The order doesn't matter: SLEAP finds them by name and uses the order of the second model.
    if sorted(first.keypoints) != sorted(second.keypoints):
        raise ModelError(
            "The two models have different keypoints: "
            f"{', '.join(first.keypoints)} and {', '.join(second.keypoints)}"
        )
    return parts, PAIRED_TYPES[second.type]


def fingerprint(parts: Sequence[Part]) -> str:
    """Identifies the weights, whatever the folders are called."""
    whole = hashlib.sha256()
    for part in parts:
        with part.files[1].open("rb") as weights:
            whole.update(f"{part.type}:".encode())
            whole.update(hashlib.file_digest(weights, "sha256").digest())
    return whole.hexdigest()


def _read_new(folder: Path, config: dict) -> Part:
    model = config["model_config"]
    skeletons = config["data_config"].get("skeletons") or []
    keypoints = [node["name"] for node in skeletons[0]["nodes"]] if skeletons else []
    backbone = _chosen(model["backbone_config"], folder)
    head = _chosen(model["head_configs"], folder)
    return Part(folder, head, Format.NEW, backbone, tuple(keypoints))


def _read_old(folder: Path, config: dict) -> Part:
    from sleap_io.io.skeleton import SkeletonDecoder

    backbone = _chosen(config["model"]["backbone"], folder)
    head = _chosen(config["model"]["heads"], folder)
    keypoints = ()
    if skeletons := config["data"]["labels"].get("skeletons"):
        skeleton = SkeletonDecoder().decode(skeletons)
        first = skeleton[0] if isinstance(skeleton, list) else skeleton
        keypoints = tuple(first.node_names)
    kind = Format.OLD_UNET if backbone == "unet" else Format.OLD_OTHER
    return Part(folder, OLD_TYPE_NAMES.get(head, head), kind, backbone, keypoints)


def _chosen(settings: dict, folder: Path) -> str:
    """SLEAP lists every possibility and sets the ones not used to null."""
    for name, value in settings.items():
        if value is not None:
            return name
    raise ModelError(f"The settings in {folder} don't say what kind of model it is")


def _common_format(parts: Sequence[Part]) -> Format:
    formats = {part.format for part in parts}
    return next(f for f in (Format.OLD_OTHER, Format.OLD_UNET, Format.NEW) if f in formats)


def _problem(folder: Path, model: Model) -> str:
    if not model.parts:
        return f"{DETAILS} names no model files"
    try:
        parts = [read_part(folder / part) for part in model.parts]
    except (OSError, ModelError) as error:
        return str(error)
    for part in parts:
        if part.format is Format.OLD_OTHER:
            return (
                f"Needs retraining: it was made with the {part.backbone} network, "
                "and SLEAP can only run old models made with UNet"
            )
    return ""


def _write(file: Path, model: Model) -> None:
    details = asdict(model)
    del details["problem"]  # found out again each time
    temporary = file.with_name(f"{file.name}.{uuid.uuid4().hex}")
    temporary.write_text(json.dumps(details, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(temporary, file)
