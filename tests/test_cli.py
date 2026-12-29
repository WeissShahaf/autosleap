"""`autosleap run` does what was typed and says with its exit code if it worked."""

import json
import shutil
from pathlib import Path

import pytest

from autosleap import cli
from autosleap.batch import predict_arguments
from autosleap.jobs import data_folder
from autosleap.library import Library

FLIES = "centered_pair_small.mp4"
OPTIONS = ["--", "--frames", "0-3", "--device", "cpu"]


@pytest.fixture(autouse=True)
def data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    for name in ("LOCALAPPDATA", "XDG_DATA_HOME", "HOME"):
        monkeypatch.setenv(name, str(tmp_path / "home"))
    return data_folder()


@pytest.fixture
def videos(sleap_samples: Path, tmp_path: Path) -> Path:
    folder = tmp_path / "videos"
    folder.mkdir()
    shutil.copy(sleap_samples / "datasets" / FLIES, folder / "one.mp4")
    shutil.copy(sleap_samples / "datasets" / FLIES, folder / "two.mp4")
    library = Library()
    source = sleap_samples / "model_ckpts"
    parts = ("centroid", "centered_instance")
    library.add([source / f"minimal_instance_{part}" for part in parts], "pair")
    library.add([source / "minimal_instance_bottomup"], "single")
    return folder


def test_topdown_runs_and_the_exit_code_tells(videos: Path, capsys) -> None:
    """Bug 8: top-down models couldn't run."""
    assert cli.main(["run", str(videos), "-m", "pair", *OPTIONS]) == 0
    assert capsys.readouterr().out.count("finished: ") == 2
    assert len(list((videos / "tracked").iterdir())) == 6

    # Nothing is replaced or skipped without being told.
    assert cli.main(["run"]) == 2
    assert "--skip" in capsys.readouterr().err
    assert cli.main(["run", "--skip"]) == 0

    (videos / "one.mp4").write_bytes((videos / "one.mp4").read_bytes()[:50_000])
    assert cli.main(["run", "--replace"]) == 1
    output = capsys.readouterr().out
    assert "failed: one.mp4 with pair: Could not read" in output
    assert "finished: two.mp4 with pair" in output


def test_what_is_typed_wins_over_the_last_run(
    videos: Path, data: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Bug 5: the video that was typed was ignored. Bug 6: a new model replaced the video."""
    started = []
    monkeypatch.setattr(cli, "_follow", lambda tasks, library, replace: started.append(tasks) or 0)

    def run(*typed: str) -> list[tuple]:
        assert cli.main(["run", *typed]) == 0
        return [(task.video.name, task.model.name, task.options) for task in started[-1]]

    one, two = str(videos / "one.mp4"), str(videos / "two.mp4")
    assert run(one, "-m", "pair", "--", "--tracking") == [("one.mp4", "pair", {"tracking": True})]
    assert run(two) == [("two.mp4", "pair", {"tracking": True})]
    assert run("-m", "single") == [("two.mp4", "single", {"tracking": True})]
    assert run("--", "--peak_threshold", "0.3") == [("two.mp4", "single", {"peak_threshold": 0.3})]
    assert run("--") == [("two.mp4", "single", {})]
    assert run() == [("two.mp4", "single", {})]
    assert json.loads((data / "settings.json").read_text(encoding="utf-8"))["videos"] == [two]


@pytest.mark.parametrize(
    ("typed", "reason"),
    [
        (["-m", "missing"], "no model called missing"),
        (["-m", "pair", "--", "--no-such-option"], "--no-such-option"),
        (["-m", "pair", "--", "--peak_threshold", "high"], "peak_threshold"),
        (["-m", "pair", "--", "--output_path", "x.slp"], "output_path"),
        (["-m", "pair", "--", "word"], "word"),
        ([], "at least one video and one model"),
    ],
)
def test_mistakes_are_explained_and_not_remembered(
    videos: Path, data: Path, capsys, typed: list[str], reason: str
) -> None:
    assert cli.main(["run", str(videos), *typed]) == 2

    assert reason in capsys.readouterr().err
    assert not (data / "settings.json").exists()


@pytest.mark.parametrize(
    "typed",
    [
        ["--tracking", "--tracker", "bytetrack", "--batch_size", "4"],
        ["--frames", "0-5,9", "--peak_threshold", "0.2", "--max_instances", "2"],
        ["--merge_thresholds", "0.9,0.7,0.5", "--ensure_grayscale"],
        ["--crop_size", "128", "--filter_overlapping", "--device", "cpu"],
    ],
)
def test_typed_options_reach_sleap_unchanged(typed: list[str]) -> None:
    options = json.loads(json.dumps(cli.read_options(typed)))

    assert cli.read_options(predict_arguments(options)) == cli.read_options(typed)


def test_damaged_settings_are_ignored(data: Path) -> None:
    data.mkdir(parents=True)
    file = data / "settings.json"
    for content in ("{", "[]", ""):
        file.write_text(content, encoding="utf-8")
        assert cli.read_settings(file) == {}
