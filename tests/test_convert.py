"""Old UNet models become new ones that give the same points."""

import json
import shutil
from pathlib import Path

import pytest
import sleap_nn

from autosleap.convert import check_old_weights, compare, convert, convert_part
from autosleap.library import Format, Library, ModelError, read_part

FLIES = "datasets/centered_pair_small.mp4"
ROBOT = "datasets/small_robot.mp4"
OLD = "legacy_models/minimal_instance.UNet"
MULTI_CLASS = "legacy_models/min_tracks_2node.UNet"


@pytest.fixture
def library(tmp_path: Path) -> Library:
    return Library(tmp_path / "models")


@pytest.mark.parametrize(
    ("folders", "video"),
    [
        ([f"{OLD}.bottomup"], FLIES),
        ([f"{OLD}.centered_instance", f"{OLD}.centroid"], FLIES),
        ([f"{MULTI_CLASS}.bottomup_multiclass"], FLIES),
        (["legacy_models/minimal_robot.UNet.single_instance"], ROBOT),
    ],
    ids=["bottomup", "topdown", "multi_class_bottomup", "single_instance"],
)
def test_converted_model_gives_the_same_points(
    sleap_samples: Path, library: Library, folders: list[str], video: str
) -> None:
    old = library.add([sleap_samples / folder for folder in folders], "old", notes="Camera 1")

    new = convert(library, "old", "new")

    assert (new.type, new.keypoints, new.notes) == (old.type, old.keypoints, "Camera 1")
    assert (new.format, new.converted_from, new.original) == (Format.NEW, "old", old.original)
    assert library.get("old") == old
    result = compare(library.folders(old), library.folders(new), sleap_samples / video, frames=5)
    assert (result.frames, result.points > 0) == (5, True)
    assert result.largest_difference < 0.001


def test_multi_class_topdown_part_gives_the_same_points(
    sleap_samples: Path, tmp_path: Path
) -> None:
    # SLEAP has no old centroid sample with these keypoints, so another one finds the animals.
    old = sleap_samples / f"{MULTI_CLASS}.topdown_multiclass"
    centroid = sleap_samples / f"{OLD}.centroid"

    convert_part(read_part(old), tmp_path / "new")

    assert read_part(tmp_path / "new").type == "multi_class_topdown"
    result = compare([centroid, old], [centroid, tmp_path / "new"], sleap_samples / FLIES, frames=5)
    assert result.points > 0
    assert result.largest_difference < 0.001


def test_weights_that_do_not_fit_stop_everything(
    sleap_samples: Path, library: Library, tmp_path: Path
) -> None:
    folder = tmp_path / "wrong"
    shutil.copytree(sleap_samples / f"{OLD}.bottomup", folder)
    settings = folder / "training_config.json"
    config = json.loads(settings.read_text(encoding="utf-8"))
    config["model"]["backbone"]["unet"]["filters"] *= 2
    settings.write_text(json.dumps(config), encoding="utf-8")

    with pytest.raises(ModelError, match="don't fit"):
        check_old_weights(read_part(folder))
    with pytest.raises(ModelError, match="don't fit"):
        convert_part(read_part(folder), tmp_path / "new")
    with pytest.raises(ModelError, match="don't fit"):
        library.add([folder], "wrong")

    assert not (tmp_path / "new").exists()
    assert library.models() == []


def test_nothing_found_is_not_the_same_points(
    sleap_samples: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = [sleap_samples / "model_ckpts/minimal_instance_bottomup"]
    load = sleap_nn.load_models
    monkeypatch.setattr(
        sleap_nn,
        "load_models",
        lambda paths, **options: load(paths, peak_threshold=1000.0, **options),
    )

    with pytest.raises(ModelError, match="nothing to compare"):
        compare(folder, folder, sleap_samples / FLIES, frames=2)


def test_convert_never_overwrites(sleap_samples: Path, library: Library) -> None:
    old = library.add([sleap_samples / "legacy_models/minimal_robot.UNet.single_instance"], "old")
    convert(library, "old", "new")

    with pytest.raises(ModelError, match="already has a model called OLD"):
        convert(library, "old", "OLD")
    with pytest.raises(ModelError, match="already has the new format"):
        convert(library, "new", "newer")

    assert library.get("old") == old
