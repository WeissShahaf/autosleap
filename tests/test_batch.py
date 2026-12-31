"""A batch gives the same results as SLEAP itself and never mixes up or loses old ones."""

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pytest
import sleap_io

from autosleap.batch import BatchError, find_videos, plan, predict_arguments, read_record, start
from autosleap.jobs import JobRunner, State
from autosleap.library import Library, Model, ModelError

FLIES = "centered_pair_small.mp4"
ROBOT = "small_robot.mp4"
NEW = "model_ckpts/minimal_instance"
FRAMES = {"frames": "0-7", "device": "cpu"}


@pytest.fixture
def library(sleap_samples: Path, tmp_path: Path) -> Library:
    library = Library(tmp_path / "models")
    pair = [sleap_samples / f"{NEW}_{part}" for part in ("centroid", "centered_instance")]
    library.add(pair, "flies")
    return library


@pytest.fixture
def videos(sleap_samples: Path, tmp_path: Path) -> Path:
    folder = tmp_path / "videos"
    folder.mkdir()
    for name in (FLIES, ROBOT):
        shutil.copy(sleap_samples / "datasets" / name, folder)
    return folder


@pytest.fixture
def runner(tmp_path: Path):
    runner = JobRunner(tmp_path / "data")
    yield runner
    runner.close()


def cut_short(video: Path) -> None:
    video.write_bytes(video.read_bytes()[:50_000])


def points(file: Path) -> list:
    """Frame, track and points of every animal."""
    return [
        (frame.frame_idx, animal.track.name if animal.track else "", animal.numpy())
        for frame in sleap_io.load_slp(file, open_videos=False)
        for animal in frame.instances
    ]


def finish(jobs: list, seconds: float = 240) -> None:
    for job in jobs:
        assert job.ended.wait(seconds), list(job.lines)


@pytest.mark.parametrize("tracking", [False, True])
def test_results_equal_sleap_predict(
    library: Library, videos: Path, runner: JobRunner, tmp_path: Path, tracking: bool
) -> None:
    options = FRAMES | ({"tracking": True} if tracking else {})
    # Flies twice around the robot, so tracks or settings that leak would show.
    shutil.copy(videos / FLIES, videos / "z_again.mp4")
    tasks = plan(find_videos([videos]), [library.get("flies")], options)

    jobs = start(tasks, library, runner)
    finish(jobs)

    assert [task.outcome for task in tasks] == [(State.FINISHED, "")] * 3, list(jobs[0].lines)
    assert sum("Loaded inference model" in line for line in jobs[0].lines) == 1
    sleap = shutil.which("sleap", path=str(Path(sys.executable).parent))
    models = [str(folder) for folder in library.folders(library.get("flies"))]
    for task in tasks:
        alone = tmp_path / "alone.slp"
        command = [sleap, "predict", "--data_path", str(task.video), "--output_path", str(alone)]
        command += ["--model_paths", models[0], "--model_paths", models[1]]
        command += ["--frames", "0-7", "--device", "cpu", *(["--tracking"] if tracking else [])]
        subprocess.run(command, check=True, capture_output=True)
        expected, result = points(alone), points(task.results[0])
        assert len(expected) > 0
        assert [item[:2] for item in result] == [item[:2] for item in expected]
        assert any(track for _, track, _ in result) == tracking
        for (_, _, one), (_, _, two) in zip(result, expected, strict=True):
            np.testing.assert_array_equal(one, two)


def test_all_three_files_and_nothing_else(
    library: Library, videos: Path, runner: JobRunner
) -> None:
    tasks = plan([videos / FLIES], [library.get("flies")], FRAMES)

    finish(start(tasks, library, runner))

    assert tasks[0].outcome == (State.FINISHED, "")
    names = {file.name for file in (videos / "tracked").iterdir()}
    stem = "centered_pair_small.flies"
    assert names == {f"{stem}.slp", f"{stem}.h5", f"{stem}.mp4"}
    slp, h5, mp4 = tasks[0].results
    assert len(sleap_io.load_analysis_h5(h5)) == 8
    source, rendered = sleap_io.load_video(videos / FLIES), sleap_io.load_video(mp4)
    assert (rendered.fps, len(rendered)) == (source.fps, 8)
    record = read_record(slp)
    assert (record["model"], record["video"]) == ("flies", FLIES)
    assert record["fingerprint"] == library.get("flies").fingerprint


def test_a_result_made_during_the_run_is_not_replaced(
    library: Library, videos: Path, runner: JobRunner
) -> None:
    tasks = plan([videos / ROBOT], [library.get("flies")], FRAMES)
    result = tasks[0].results[1]
    result.parent.mkdir()
    result.write_text("precious")

    finish(start(tasks, library, runner))

    state, reason = tasks[0].outcome
    assert state is State.FAILED
    assert "after this run was started" in reason
    assert result.read_text() == "precious"
    assert [file.name for file in result.parent.iterdir()] == [result.name]


def test_video_without_animals_gives_results_too(
    library: Library, videos: Path, runner: JobRunner
) -> None:
    nothing = {"device": "cpu", "filter_min_instance_score": 1000.0, "no_empty_frames": True}
    tasks = plan([videos / ROBOT], [library.get("flies")], nothing)

    finish(start(tasks, library, runner))

    assert tasks[0].outcome == (State.FINISHED, "")
    assert points(tasks[0].results[0]) == []
    assert len(sleap_io.load_video(tasks[0].results[2])) == 166


def test_bad_video_keeps_its_old_results_and_the_others_run(
    library: Library, videos: Path, runner: JobRunner
) -> None:
    """Bug 3: old results passed as new when a repeat run failed."""
    tasks = plan([videos / FLIES, videos / ROBOT], [library.get("flies")], FRAMES)
    finish(start(tasks, library, runner))
    before = {file: file.read_bytes() for file in tasks[0].results}
    cut_short(videos / FLIES)

    again = plan([videos / FLIES, videos / ROBOT], [library.get("flies")], FRAMES)
    assert [task.found for task in again] == ["from this model"] * 2
    with pytest.raises(BatchError, match="skip or replace"):
        start(again, library, runner)
    jobs = start(again, library, runner, replace=True)
    finish(jobs)

    state, reason = again[0].outcome
    assert state is State.FAILED
    assert "Could not read" in reason
    assert again[1].outcome == (State.FINISHED, "")
    assert (jobs[0].state, jobs[0].reason) == (State.FAILED, "1 of 2 videos failed")
    assert {file: file.read_bytes() for file in before} == before
    assert not list((videos / "tracked").glob(".*"))


def test_skip_keeps_results(library: Library, videos: Path, runner: JobRunner) -> None:
    tasks = plan([videos / FLIES], [library.get("flies")], FRAMES)
    for file in tasks[0].results:
        file.parent.mkdir(exist_ok=True)
        file.write_bytes(b"old")

    again = plan([videos / FLIES], [library.get("flies")], FRAMES)

    assert again[0].found == "from an unknown model"
    assert start(again, library, runner, replace=False) == []
    assert again[0].outcome == (State.SKIPPED, "")
    assert again[0].results[0].read_bytes() == b"old"


def test_results_say_where_they_come_from(
    sleap_samples: Path, library: Library, videos: Path, runner: JobRunner
) -> None:
    finish(start(plan([videos / FLIES], [library.get("flies")], FRAMES), library, runner))
    video = [videos / FLIES]

    assert plan(video, [library.get("flies")], {})[0].found == "from this model with other options"
    library.remove("flies")
    other = library.add([sleap_samples / f"{NEW}_bottomup"], "flies")
    assert plan(video, [other], FRAMES)[0].found == "from another model, then called flies"


def test_same_name_with_another_type_gives_two_results(library: Library, videos: Path) -> None:
    """Bug 6: a.mp4 and a.avi gave a single result."""
    model = library.get("flies")
    shutil.copy(videos / FLIES, videos / "a.mp4")
    assert plan([videos / "a.mp4"], [model], {})[0].results[0].name == "a.flies.slp"
    shutil.copy(videos / FLIES, videos / "A.avi")

    tasks = plan([videos / "a.mp4", videos / "A.avi"], [model], {})

    assert [task.results[0].name for task in tasks] == ["a.mp4.flies.slp", "A.avi.flies.slp"]
    # The name doesn't depend on which of the two is in the batch.
    assert plan([videos / "a.mp4"], [model], {})[0].results == tasks[0].results


def test_names_that_become_the_same_are_refused(
    sleap_samples: Path, library: Library, videos: Path
) -> None:
    source = sleap_samples / f"{NEW}_bottomup"
    models = [library.add([source], "c"), library.add([source], "b.c")]
    shutil.copy(videos / FLIES, videos / "a.mp4")
    shutil.copy(videos / FLIES, videos / "a.b.mp4")

    with pytest.raises(BatchError, match=r"both be called a\.b\.c\.slp"):
        plan([videos / "a.mp4", videos / "a.b.mp4"], models, {})


def test_find_videos(videos: Path, tmp_path: Path) -> None:
    (videos / "notes.txt").write_text("text", encoding="utf-8")
    (videos / "._a.mp4").write_bytes(b"")
    (videos / "tracked").mkdir()
    (videos / "labels.slp").write_bytes(b"")

    assert find_videos([videos, videos / ROBOT]) == [videos / FLIES, videos / ROBOT]
    with pytest.raises(BatchError, match="no videos"):
        find_videos([videos / "tracked"])
    with pytest.raises(BatchError, match="doesn't exist"):
        find_videos([tmp_path / "missing.mp4"])
    with pytest.raises(BatchError, match="not a video"):
        find_videos([videos / "labels.slp"])


def test_plan_refuses_what_cannot_run(library: Library, videos: Path) -> None:
    broken = Model("old", "", "old_other", (), (), "", (), "", problem="Needs retraining")

    with pytest.raises(ModelError, match="old: Needs retraining"):
        plan([videos / FLIES], [broken], {})
    with pytest.raises(BatchError, match="output_path"):
        plan([videos / FLIES], [library.get("flies")], {"output_path": "x.slp"})
    with pytest.raises(BatchError, match="at least one"):
        plan([], [library.get("flies")], {})


def test_chosen_options_win_over_those_of_the_model(library: Library, videos: Path) -> None:
    library.change("flies", options={"tracking": True, "peak_threshold": 0.5})

    task = plan([videos / FLIES], [library.get("flies")], {"peak_threshold": 0.3})[0]

    assert task.options == {"tracking": True, "peak_threshold": 0.3}
    off = plan([videos / FLIES], [library.get("flies")], {"tracking": False})[0]
    assert "--tracking" not in predict_arguments(off.options)


def test_cancel_leaves_no_half_results(library: Library, videos: Path, runner: JobRunner) -> None:
    tasks = plan(find_videos([videos]), [library.get("flies")], {"device": "cpu"})
    jobs = start(tasks, library, runner)
    deadline = time.monotonic() + 120
    while not jobs[0].progress and time.monotonic() < deadline:
        time.sleep(0.05)
    assert jobs[0].progress, list(jobs[0].lines)

    runner.cancel(jobs[0])
    finish(jobs, 20)

    assert [task.outcome for task in tasks] == [(State.CANCELLED, "")] * 2
    assert list((videos / "tracked").iterdir()) == []


APP = """
import sys, time
from pathlib import Path
from autosleap.batch import plan, start
from autosleap.jobs import JobRunner
from autosleap.library import Library
library, runner = Library(Path(sys.argv[1])), JobRunner(Path(sys.argv[2]))
tasks = plan([Path(sys.argv[3])], [library.get("flies")], {"device": "cpu"})
job = start(tasks, library, runner)[0]
while not job.progress:
    time.sleep(0.05)
print(job._process.pid, flush=True)
time.sleep(600)
"""


def test_sleap_stops_when_autosleap_is_killed(
    library: Library, videos: Path, tmp_path: Path
) -> None:
    arguments = [str(library.folder), str(tmp_path / "data"), str(videos / FLIES)]
    app = subprocess.Popen(
        [sys.executable, "-c", APP, *arguments], stdout=subprocess.PIPE, text=True
    )
    worker = int(app.stdout.readline())
    assert is_running(worker)

    app.kill()
    app.wait()

    deadline = time.monotonic() + 20
    while is_running(worker) and time.monotonic() < deadline:
        time.sleep(0.1)
    assert not is_running(worker)
    app.stdout.close()


def test_worker_stops_when_its_input_ends(
    library: Library, videos: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Also while it prints nothing, which is when a broken output alone wouldn't stop it."""
    runner = JobRunner(tmp_path / "data")
    monkeypatch.setattr(runner, "add", lambda job: job)
    tasks = plan([videos / FLIES], [library.get("flies")], {"device": "cpu"})
    job = start(tasks, library, runner)[0]
    output = tmp_path / "output.txt"
    with output.open("w") as file:
        worker = subprocess.Popen(
            job.arguments, stdin=subprocess.PIPE, stdout=file, stderr=file, start_new_session=True
        )
    worker.stdin.write(f"{job.input}\n".encode())
    worker.stdin.flush()
    deadline = time.monotonic() + 120
    while "n_processed" not in output.read_text(errors="replace") and time.monotonic() < deadline:
        time.sleep(0.05)
    assert worker.poll() is None, output.read_text(errors="replace")

    worker.stdin.close()

    worker.wait(10)
    assert not any(file.exists() for file in tasks[0].results)
    runner.close()


def is_running(pid: int) -> bool:
    if sys.platform == "win32":
        command = ["tasklist", "/FI", f"PID eq {pid}", "/NH"]
        return (
            str(pid) in subprocess.run(command, check=False, capture_output=True, text=True).stdout
        )
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def test_switch_that_is_off_reaches_sleap_if_it_has_an_off_flag():
    # Without --ensure_rgb or --no-ensure_rgb, SLEAP takes the setting from the model.
    assert predict_arguments({"ensure_rgb": False}) == ["--no-ensure_rgb"]
    assert predict_arguments({"tracking": False}) == []


def test_makes_only_the_files_that_were_chosen(
    library: Library, videos: Path, runner: JobRunner
) -> None:
    flies = [library.get("flies")]
    finish(start(plan([videos / FLIES], flies, FRAMES), library, runner))
    slp, h5, mp4 = plan([videos / FLIES], flies, FRAMES)[0].results
    before = mp4.stat().st_mtime_ns

    tasks = plan([videos / FLIES], flies, FRAMES, exports=[".mp4"])
    finish(start(tasks, library, runner, replace=True))

    assert tasks[0].outcome == (State.FINISHED, "")
    # The old .h5 would pass as a result of the new run.
    assert slp.exists() and mp4.stat().st_mtime_ns > before and not h5.exists()


def test_failed_run_keeps_old_files_that_were_not_chosen(
    library: Library, videos: Path, runner: JobRunner
) -> None:
    flies = [library.get("flies")]
    finish(start(plan([videos / FLIES], flies, FRAMES), library, runner))
    cut_short(videos / FLIES)

    tasks = plan([videos / FLIES], flies, FRAMES, exports=[])
    finish(start(tasks, library, runner, replace=True))

    assert tasks[0].outcome[0] is State.FAILED
    assert all(path.exists() for path in tasks[0].results)


def test_says_what_it_is_doing_and_how_much_it_found(
    library: Library, videos: Path, runner: JobRunner
) -> None:
    tasks = plan([videos / FLIES], [library.get("flies")], FRAMES)
    assert tasks[0].report == {}

    jobs = start(tasks, library, runner)
    finish(jobs)

    steps = [item["step"] for item in jobs[0].results if "step" in item]
    assert steps == ["Exporting", "Making the video"]
    saved = points(tasks[0].results[0])
    assert (tasks[0].report["frames"], tasks[0].report["detections"]) == (8, len(saved))
    assert len(saved) > 0
