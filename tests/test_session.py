"""The state behind the window, without a browser."""

import json
import shutil
import time
from pathlib import Path

import pytest

from autosleap.batch import BatchError
from autosleap.jobs import State
from autosleap.library import Library
from autosleap.session import Session

FLIES = "centered_pair_small.mp4"
SHORT = {"frames": "0-7", "device": "cpu"}


def wait(condition, seconds: float = 240) -> None:
    end = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < end, "took too long"
        time.sleep(0.05)


@pytest.fixture
def data(sleap_samples: Path, tmp_path: Path) -> Path:
    """A data folder with one model, and a folder with one video."""
    parts = ("centroid", "centered_instance")
    folders = [sleap_samples / f"model_ckpts/minimal_instance_{part}" for part in parts]
    Library(tmp_path / "data" / "models").add(folders, "flies")
    (tmp_path / "videos").mkdir()
    shutil.copy(sleap_samples / "datasets" / FLIES, tmp_path / "videos")
    settings = {"library": str(tmp_path / "data" / "models"), "options": SHORT, "future": 1}
    (tmp_path / "data" / "settings.json").write_text(json.dumps(settings))
    return tmp_path / "data"


@pytest.fixture
def session(data: Path):
    session = Session(data)
    wait(lambda: session.models)
    yield session
    session.close()


def test_choices_are_remembered_and_shared_with_the_command(session: Session, data: Path) -> None:
    video = data.parent / "videos" / FLIES
    session.add_videos([video.parent])
    session.tick_model("flies", True)
    session.set_option("tracking", True)

    saved = json.loads((data / "settings.json").read_text())
    assert (saved["videos"], saved["models"]) == ([str(video)], ["flies"])
    assert saved["options"] == SHORT | {"tracking": True}
    assert saved["future"] == 1

    session.tick_video(video, False)
    session.set_option("tracking", None)
    again = Session(data)
    assert (again.videos, again.ticked, again.options) == ([video], [], SHORT)
    again.close()


def test_opens_although_saved_files_are_gone_or_damaged(data: Path) -> None:
    gone = data.parent / "gone.mp4"
    saved = {"videos": [str(gone), 5], "models": "flies", "options": 3, "exports": 1}
    (data / "settings.json").write_text(json.dumps(saved))
    session = Session(data)
    assert (session.ticked, session.chosen, session.options) == ([gone], [], {})
    with pytest.raises(BatchError, match=r"gone\.mp4"):
        session.plan()
    session.close()


def test_runs_what_is_ticked_and_shows_the_video(session: Session, data: Path) -> None:
    video = data.parent / "videos" / FLIES
    session.add_videos([video])
    session.tick_model("flies", True)
    session.save(exports=[])
    wait(lambda: video in session.details)
    details = session.details[video]
    assert (details.frames, details.fps, details.width, details.height) == (1100, 15, 384, 384)
    assert details.picture.startswith("data:image/jpeg")

    session.start(session.plan(), None)
    assert session.busy
    wait(lambda: not session.busy)

    assert session.task(video, "flies").outcome == (State.FINISHED, "")
    assert [file.suffix for file in (video.parent / "tracked").iterdir()] == [".slp"]
    task = session.task(video, "flies")
    assert session.saved(task) is None  # looked up in another thread, a network drive can hang
    wait(lambda: session.saved(task))
    assert [name for name, _ in session.saved(task).files] == [task.results[0].name]


def test_cancel_stops_every_model_of_the_batch(session: Session, data: Path) -> None:
    folders = session.library.folders(session.models[0])
    session.library.add(folders, "again")
    session.read_models()
    session.add_videos([data.parent / "videos"])
    for name in ("flies", "again"):
        session.tick_model(name, True)
    session.start(session.plan(), None)
    wait(lambda: any(task.job.state is State.RUNNING for task in session.tasks))

    session.cancel()
    wait(lambda: not session.busy)

    assert [task.outcome[0] for task in session.tasks] == [State.CANCELLED] * 2
    assert session.tasks[1].job.log is None  # it never started


def test_damaged_video_has_no_details(session: Session, tmp_path: Path) -> None:
    video = tmp_path / "videos" / FLIES
    video.write_bytes(video.read_bytes()[:50_000])
    assert session.read_picture(video).frames == 0


def test_a_video_that_was_looked_at_can_be_replaced(session: Session, tmp_path: Path) -> None:
    video = tmp_path / "videos" / FLIES
    details = session.read_picture(video)
    assert details.frames == 1100
    video.unlink()  # fails on Windows if it is still open
