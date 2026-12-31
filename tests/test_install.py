"""The installed SLEAP tools start, and SLEAP can predict on a video."""

import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
import sleap_io


def run_tool(name: str, *args: str) -> str:
    """Run a command line tool from this environment and return what it printed."""
    tool = shutil.which(name, path=str(Path(sys.executable).parent))
    assert tool, f"{name} is not installed"
    result = subprocess.run(
        [tool, *args],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout


@pytest.mark.parametrize("tool", ["sleap", "sio", "sleap-nn"])
def test_tool_starts(tool: str) -> None:
    run_tool(tool, "--help")


def test_old_unet_model_predicts(sleap_samples: Path, tmp_path: Path) -> None:
    output = tmp_path / "robot.slp"
    run_tool(
        "sleap",
        "predict",
        "--data_path", str(sleap_samples / "datasets" / "small_robot.mp4"),
        "--model_paths", str(sleap_samples / "legacy_models" / "minimal_robot.UNet.single_instance"),
        "--output_path", str(output),
        "--device", "cpu",
    )  # fmt: skip

    labels = sleap_io.load_slp(output, open_videos=False)

    assert len(labels) == 166
    points = {frame.frame_idx: frame.instances[0].numpy() for frame in labels}
    # Recorded with sleap 1.6.6 on Linux.
    expected = {
        0: [[319.80, 47.93], [311.98, 143.91]],
        79: [[312.29, 55.93], [311.96, 143.90]],
        159: [[312.61, 47.57], [311.92, 144.05]],
    }
    for index, value in expected.items():
        np.testing.assert_allclose(points[index], value, atol=0.5)


def test_exported_model_finds_the_same(sleap_samples: Path, tmp_path: Path) -> None:
    video = sleap_samples / "datasets" / "centered_pair_small.mp4"
    parts = ("minimal_instance_centroid", "minimal_instance_centered_instance")
    models = [str(sleap_samples / "model_ckpts" / part) for part in parts]
    exported = str(tmp_path / "fly.export")
    run_tool("sleap", "export-model", *models, "--output", exported)

    found = []
    for name, given in (("normal", models), ("exported", [exported])):
        output = tmp_path / f"{name}.slp"
        run_tool(
            "sleap",
            "predict",
            "--data_path", str(video),
            *(argument for path in given for argument in ("--model_paths", path)),
            "--output_path", str(output),
            "--frames", "0-4",
            "--device", "cpu",
        )  # fmt: skip
        labels = sleap_io.load_slp(output, open_videos=False)
        found.append([sorted(i.numpy().tolist() for i in frame.instances) for frame in labels])

    assert np.shape(found[0])[:2] == (5, 2)  # two flies in each frame
    # An exported model rounds points to its grid, which is 2 pixels here.
    np.testing.assert_allclose(found[1], found[0], atol=3)
