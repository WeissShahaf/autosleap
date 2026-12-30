"""Turn old UNet models into the format SLEAP uses now.

The window runs this file as a program of its own, so PyTorch's memory is free again afterwards.
"""

import json
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import torch

from autosleap.library import Format, Library, Model, ModelError, Part, read_part
from autosleap.worker import read_work


@dataclass(frozen=True)
class Comparison:
    """How far apart the predictions of two models are."""

    frames: int
    points: int
    largest_difference: float  # in pixels


def convert(library: Library, name: str, new_name: str) -> Model:
    """Add a converted copy of an old model to the library. The old one stays."""
    old = library.get(name)
    if old.problem:
        raise ModelError(old.problem)
    if old.format is not Format.OLD_UNET:
        raise ModelError(f"{name} already has the new format")
    with tempfile.TemporaryDirectory(prefix="autosleap-") as temporary:
        folders = []
        for part in map(read_part, library.folders(old)):
            if part.format is Format.NEW:
                folders.append(part.folder)
            else:
                folders.append(Path(temporary) / part.type)
                convert_part(part, folders[-1])
        return library.add(
            folders,
            new_name,
            options=old.options,
            notes=old.notes,
            converted_from=name,
            original=old.original,
        )


def convert_part(part: Part, target: Path) -> None:
    """Write one old model folder in the new format."""
    import lightning
    from omegaconf import OmegaConf
    from sleap_nn.inference.loaders import _load_training_config
    from sleap_nn.legacy_models import get_keras_first_layer_channels, load_legacy_model

    model = load_legacy_model(str(part.folder))
    check_old_weights(part, model)
    config, _ = _load_training_config(str(part.folder))
    # The old settings can be wrong about the colour channels. The weights can't.
    if channels := get_keras_first_layer_channels(str(part.files[1])):
        config.model_config.backbone_config.unet.in_channels = channels

    target.mkdir(parents=True)
    weights = {f"model.{key}": value for key, value in model.state_dict().items()}
    checkpoint = {
        "state_dict": weights,
        "pytorch-lightning_version": lightning.__version__,
        "epoch": 0,
        "global_step": 0,
    }
    torch.save(checkpoint, target / "best.ckpt")
    OmegaConf.save(config, target / "training_config.yaml")


def check_old_weights(part: Part, model: torch.nn.Module | None = None) -> None:
    """Stop if a weight of an old model doesn't fit.

    SLEAP only logs a warning then and goes on with random weights in that place.
    The offset refinement head is the exception: SLEAP has no place for it any more and
    refines the points in another way, so it is left out with the old files too.
    """
    from sleap_nn import legacy_models as legacy

    model = model or legacy.load_legacy_model(str(part.folder))
    old = legacy.load_keras_weights(str(part.files[1]))
    places = legacy.map_legacy_to_pytorch_layers(old, model)
    loaded = model.state_dict()
    unused = sorted(key for key in old.keys() - places.keys() if "/OffsetRefinementHead" not in key)
    empty = sorted(loaded.keys() - set(places.values()))
    wrong = [
        key
        for key, place in places.items()
        if key in old and not (place in loaded and _same_weights(key, old[key], loaded[place]))
    ]
    if unused or empty or wrong or len(set(places.values())) != len(places):
        names = ", ".join([*unused, *empty, *wrong][:5])
        raise ModelError(f"These weights of the old {part.type} model don't fit: {names}")


def compare(
    first: Sequence[Path], second: Sequence[Path], video: Path, frames: int = 20, device="cpu"
) -> Comparison:
    """Predict the first frames of a video with two models."""
    import sleap_nn

    results = []
    for folders in (first, second):
        predictor = sleap_nn.load_models([str(folder) for folder in folders], device=device)
        labels = predictor.predict(str(video), frames=list(range(frames)))
        results.append({frame.frame_idx: _points(frame) for frame in labels})
    one, two = results
    shapes = [{index: points.shape for index, points in result.items()} for result in results]
    if shapes[0] != shapes[1]:
        raise ModelError("The two models don't find the same number of animals")
    pairs = [(one[index], two[index]) for index in one]
    if any((np.isnan(a) != np.isnan(b)).any() for a, b in pairs):
        raise ModelError("The two models don't find the same keypoints")
    found = [np.abs(a - b)[~np.isnan(a)] for a, b in pairs]
    differences = np.concatenate(found) if found else np.empty(0)
    if not differences.size:
        raise ModelError("The models found nothing in these frames, so there is nothing to compare")
    return Comparison(len(pairs), differences.size // 2, float(differences.max()))


def _points(frame) -> np.ndarray:
    """All points of a frame, the animals in a fixed order."""
    animals = [animal.numpy() for animal in frame.instances]
    animals.sort(key=lambda points: tuple(np.nan_to_num(np.nanmean(points, axis=0))))
    return np.stack(animals) if animals else np.empty((0, 0, 2))


def _same_weights(key: str, old: np.ndarray, new: torch.Tensor) -> bool:
    if old.ndim == 4:
        # Keras: height, width, in, out. PyTorch: out, in, height, width. Reversed for upsampling.
        old = old.transpose(3, 2, 0, 1)
    elif old.ndim == 2:
        old = old.T
    return old.shape == tuple(new.shape) and np.array_equal(old, new.cpu().numpy())


def main() -> int:
    """Add, convert or compare models, as the window asks."""
    work = read_work()
    library = Library(Path(work["library"]))
    done = {}
    try:
        if work["do"] == "add":
            library.add([Path(folder) for folder in work["folders"]], work["name"])
        elif work["do"] == "convert":
            convert(library, work["name"], work["new_name"])
        else:
            one, two = (library.folders(library.get(work[key])) for key in ("first", "second"))
            done = asdict(compare(one, two, Path(work["video"]), work["frames"]))
    except Exception as error:  # noqa: BLE001 - the window shows the reason
        message = " ".join(str(error).split()) or type(error).__name__
        print(json.dumps({"error": True, "message": message}), flush=True)
        return 1
    print(json.dumps({"autosleap": done}), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
