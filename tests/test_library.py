"""The library keeps its own copies of models and refuses what can't run."""

import json
import shutil
from pathlib import Path

import pytest
import yaml

from autosleap.library import (
    Format,
    Library,
    ModelError,
    check_name,
    check_parts,
    fingerprint,
    read_part,
)

NEW = "model_ckpts/minimal_instance"
OLD = "legacy_models/minimal_instance.UNet"


@pytest.fixture
def library(tmp_path: Path) -> Library:
    return Library(tmp_path / "models")


def pair(samples: Path, second: str = "centered_instance") -> list[Path]:
    return [samples / f"{NEW}_{second}", samples / f"{NEW}_centroid"]


def contents(folder: Path) -> dict[str, bytes]:
    return {str(f.relative_to(folder)): f.read_bytes() for f in folder.rglob("*") if f.is_file()}


@pytest.mark.parametrize(
    ("folder", "model_type", "kind", "keypoints"),
    [
        (f"{NEW}_bottomup", "bottomup", Format.NEW, ("A", "B")),
        (f"{NEW}_single_instance", "single_instance", Format.NEW, ("A", "B")),
        (f"{NEW}_multiclass_bottomup", "multi_class_bottomup", Format.NEW, ("A", "B")),
        (f"{OLD}.bottomup", "bottomup", Format.OLD_UNET, ("A", "B")),
        (
            "legacy_models/minimal_robot.UNet.single_instance",
            "single_instance",
            Format.OLD_UNET,
            ("A", "B"),
        ),
        (
            "legacy_models/min_tracks_2node.UNet.bottomup_multiclass",
            "multi_class_bottomup",
            Format.OLD_UNET,
            ("head", "thorax"),
        ),
    ],
)
def test_type_and_keypoints_come_from_the_files(
    sleap_samples: Path, library: Library, folder: str, model_type: str, kind: Format, keypoints
) -> None:
    model = library.add([sleap_samples / folder], "fly")

    assert (model.type, model.format, model.keypoints) == (model_type, kind, keypoints)
    assert model.problem == ""


@pytest.mark.parametrize(
    ("second", "model_type"),
    [("centered_instance", "topdown"), ("multiclass_centered_instance", "multi_class_topdown")],
)
def test_topdown_pair_is_one_entry(
    sleap_samples: Path, library: Library, second: str, model_type: str
) -> None:
    model = library.add(pair(sleap_samples, second), "fly")

    assert [entry.name for entry in library.models()] == ["fly"]
    assert model.type == model_type
    assert model.parts[0] == "centroid"
    assert len(library.folders(model)) == 2


def test_only_needed_files_are_copied_and_the_original_stays(
    sleap_samples: Path, library: Library
) -> None:
    source = sleap_samples / f"{NEW}_bottomup"
    before = contents(source)

    model = library.add([source], "fly", notes="Kept", options={"peak_threshold": 0.3})

    assert contents(source) == before
    copied = contents(library.folder / "fly")
    assert {Path(name).name for name in copied} == {
        "model.json",
        "best.ckpt",
        "training_config.yaml",
    }
    assert library.size(model) == sum(map(len, copied.values()))
    assert (model.notes, model.options) == ("Kept", {"peak_threshold": 0.3})
    assert model.original == (str(source),)


@pytest.mark.parametrize(
    ("names", "reason"),
    [
        (["centroid"], "Add its centered-instance model"),
        (["centered_instance"], "Add its centroid model"),
        (["multiclass_centered_instance"], "Add its centroid model"),
        (["centroid", "centroid"], "needs one centroid and one"),
        (["centroid", "bottomup"], "needs one centroid and one"),
        ([], "Choose one model folder"),
    ],
)
def test_wrong_parts_are_refused(
    sleap_samples: Path, library: Library, names: list[str], reason: str
) -> None:
    with pytest.raises(ModelError, match=reason):
        library.add([sleap_samples / f"{NEW}_{name}" for name in names], "fly")

    assert library.models() == []


def test_parts_with_other_keypoints_are_refused(sleap_samples: Path) -> None:
    head_thorax = sleap_samples / "legacy_models/min_tracks_2node.UNet.topdown_multiclass"

    with pytest.raises(ModelError, match="different keypoints: A, B and head, thorax"):
        check_parts([head_thorax, sleap_samples / f"{OLD}.centroid"])


def test_keypoints_in_another_order_are_accepted(
    sleap_samples: Path, library: Library, tmp_path: Path
) -> None:
    centroid = tmp_path / "centroid"
    shutil.copytree(sleap_samples / f"{NEW}_centroid", centroid)
    settings = centroid / "training_config.yaml"
    config = yaml.safe_load(settings.read_text(encoding="utf-8"))
    config["data_config"]["skeletons"][0]["nodes"].reverse()
    settings.write_text(yaml.safe_dump(config), encoding="utf-8")
    assert read_part(centroid).keypoints == ("B", "A")

    model = library.add([centroid, sleap_samples / f"{NEW}_centered_instance"], "fly")

    assert model.keypoints == ("A", "B")


def test_folder_without_weights_or_settings_is_refused(
    sleap_samples: Path, library: Library, tmp_path: Path
) -> None:
    broken = tmp_path / "broken"
    shutil.copytree(sleap_samples / f"{NEW}_bottomup", broken)
    settings = broken / "training_config.yaml"

    settings.write_text("data_config: [", encoding="utf-8")
    with pytest.raises(ModelError, match="damaged"):
        library.add([broken], "fly")
    settings.write_text("", encoding="utf-8")
    with pytest.raises(ModelError, match="damaged"):
        library.add([broken], "fly")
    shutil.copy(sleap_samples / f"{NEW}_bottomup" / settings.name, settings)
    (broken / "best.ckpt").unlink()
    with pytest.raises(ModelError, match=r"best\.ckpt is missing"):
        library.add([broken], "fly")
    with pytest.raises(ModelError, match="not a SLEAP model"):
        library.add([tmp_path], "fly")


@pytest.mark.parametrize(
    "name",
    [
        "",
        "  ",
        "a/b",
        "a\\b",
        "a:b",
        "what?",
        "CON",
        "nul.txt",
        "com1",
        "end.",
        ".hidden",
        "x" * 81,
    ],
)
def test_names_that_cannot_be_files_are_refused(name: str) -> None:
    with pytest.raises(ModelError):
        check_name(name)


def test_name_is_taken_whatever_its_case(sleap_samples: Path, library: Library) -> None:
    library.add([sleap_samples / f"{NEW}_bottomup"], "Fly")

    with pytest.raises(ModelError, match="already has a model called fly"):
        library.add([sleap_samples / f"{NEW}_single_instance"], " fly ")


def test_same_weights_are_found_under_another_name(
    sleap_samples: Path, library: Library, tmp_path: Path
) -> None:
    library.add(pair(sleap_samples), "fly")
    moved = [Path(shutil.copytree(f, tmp_path / str(i))) for i, f in enumerate(pair(sleap_samples))]

    parts, _ = check_parts(moved)
    assert library.same_weights(fingerprint(parts)) == ["fly"]
    other, _ = check_parts([sleap_samples / f"{NEW}_bottomup"])
    assert library.same_weights(fingerprint(other)) == []


def test_interrupted_copy_is_never_listed(
    sleap_samples: Path, library: Library, monkeypatch: pytest.MonkeyPatch
) -> None:
    copy = shutil.copyfile

    def stop_at_weights(source: Path, target: Path) -> None:
        copy(source, target)
        if source.name == "best.ckpt":
            # What a crash leaves: nothing is cleaned up, and the entry isn't there.
            assert library.models() == []
            raise KeyboardInterrupt

    monkeypatch.setattr(shutil, "copyfile", stop_at_weights)
    with pytest.raises(KeyboardInterrupt):
        library.add([sleap_samples / f"{NEW}_bottomup"], "fly")

    assert list(library.folder.iterdir()) == []


def test_folder_left_by_a_crash_is_not_listed(sleap_samples: Path, library: Library) -> None:
    library.add([sleap_samples / f"{NEW}_bottomup"], "fly")

    (library.folder / "fly").rename(library.folder / ".adding-1")

    assert library.models() == []


def test_copy_that_differs_is_refused(
    sleap_samples: Path, library: Library, monkeypatch: pytest.MonkeyPatch
) -> None:
    copy = shutil.copyfile

    def cut_short(source: Path, target: Path) -> None:
        copy(source, target)
        if source.name == "best.ckpt":
            target.write_bytes(source.read_bytes()[:-1])

    monkeypatch.setattr(shutil, "copyfile", cut_short)
    with pytest.raises(ModelError, match="differs"):
        library.add([sleap_samples / f"{NEW}_bottomup"], "fly")

    assert library.models() == []


def test_damaged_entry_is_listed_with_its_problem(sleap_samples: Path, library: Library) -> None:
    for name in ("one", "two", "three"):
        library.add([sleap_samples / f"{NEW}_bottomup"], name)
    (library.folder / "one" / "bottomup" / "best.ckpt").unlink()
    (library.folder / "two" / "model.json").write_text("{", encoding="utf-8")

    problems = {model.name: model.problem for model in library.models()}

    assert "best.ckpt is missing" in problems["one"]
    assert "can't be read" in problems["two"]
    assert problems["three"] == ""


def test_old_model_without_unet_needs_retraining(
    sleap_samples: Path, library: Library, tmp_path: Path
) -> None:
    # SLEAP publishes no such sample, so this is a UNet sample that says it is a ResNet.
    folder = tmp_path / "resnet"
    shutil.copytree(sleap_samples / f"{OLD}.bottomup", folder)
    settings = folder / "training_config.json"
    config = json.loads(settings.read_text(encoding="utf-8"))
    config["model"]["backbone"] |= {"resnet": config["model"]["backbone"]["unet"], "unet": None}
    settings.write_text(json.dumps(config), encoding="utf-8")

    model = library.add([folder], "old")

    assert model.format is Format.OLD_OTHER
    assert "Needs retraining" in model.problem
    assert "resnet" in model.problem


def test_change_and_remove(sleap_samples: Path, library: Library) -> None:
    source = sleap_samples / f"{NEW}_bottomup"
    before = contents(source)
    library.add([source], "fly")
    library.add([source], "mouse")

    changed = library.change("fly", options={"tracking": True}, notes="New camera")
    library.remove("mouse")

    assert (changed.options, changed.notes) == ({"tracking": True}, "New camera")
    assert library.models() == [changed]
    assert [folder.name for folder in library.folder.iterdir()] == ["fly"]
    assert contents(source) == before
    with pytest.raises(ModelError, match="no model called mouse"):
        library.get("mouse")


def test_read_part_uses_the_new_files_when_both_are_there(
    sleap_samples: Path, tmp_path: Path
) -> None:
    folder = tmp_path / "both"
    shutil.copytree(sleap_samples / f"{NEW}_bottomup", folder)
    shutil.copytree(sleap_samples / f"{OLD}.bottomup", folder, dirs_exist_ok=True)

    assert read_part(folder).format is Format.NEW
