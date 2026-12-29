"""Jobs run one at a time, tell the truth about how they ended, and stop when asked."""

import subprocess
import sys
import time
from pathlib import Path

import pytest

from autosleap.commands import load_commands
from autosleap.jobs import Job, JobRunner, State

# Starts a child that adds to a file five times a second, like SLEAP's launcher and workers.
PARENT_AND_CHILD = """
import subprocess, sys
child = "import sys, time\\nwhile True:\\n open(sys.argv[1], 'a').write('x'); time.sleep(0.2)"
print("started", flush=True)
subprocess.run([sys.executable, "-c", child, sys.argv[1]])
"""


@pytest.fixture
def runner(tmp_path: Path):
    runner = JobRunner(tmp_path / "data")
    yield runner
    runner.close()


def python(code: str, *arguments: object, **options) -> Job:
    return Job([sys.executable, "-c", code, *map(str, arguments)], **options)


def wait_for(condition, seconds: float = 30) -> None:
    end = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < end, "Waited too long"
        time.sleep(0.05)


def assert_not_growing(file: Path) -> None:
    size = file.stat().st_size
    time.sleep(1)
    assert file.stat().st_size == size


def test_bug_2_folders_are_created_and_the_start_folder_does_not_matter(
    runner: JobRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    output = tmp_path / "videos" / "tracked" / "result.txt"
    job = runner.add(python("import sys; open(sys.argv[1], 'w')", output, outputs=[output]))
    assert job.ended.wait(30)
    assert (job.state, job.reason) == (State.FINISHED, "")
    assert output.exists()
    assert list(elsewhere.iterdir()) == []


@pytest.mark.parametrize("old_file", [False, True])
def test_bug_4_success_needs_the_files(runner: JobRunner, tmp_path: Path, old_file: bool) -> None:
    output = tmp_path / "result.slp"
    if old_file:
        output.write_text("from an earlier run")
    job = runner.add(python("print('all good')", outputs=[output]))
    assert job.ended.wait(30)
    assert job.state is State.FAILED
    assert str(output) in job.reason


def test_bug_4_sleap_error_becomes_the_reason(
    runner: JobRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # With this setting, SLEAP prints colours into a pipe on Linux.
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    # SLEAP breaks its messages into lines of 80 characters, unless it is told otherwise.
    missing = tmp_path / "a folder with a long name" / "and one more inside it" / "missing.slp"
    values = {"input_opt": missing, "output_path": tmp_path / "out.slp"}
    job = runner.add(Job(load_commands()["convert"].arguments(values)))
    assert job.ended.wait(120)
    assert job.state is State.FAILED
    assert job.reason.startswith("Invalid value for '-i' / '--input'")
    assert job.reason.endswith("missing.slp' does not exist.")
    assert not any(" " * 50 in line or "─" * 50 in line for line in job.lines)
    log = job.log.read_text(encoding="utf-8")
    assert job.reason in log
    assert "\x1b" not in job.reason + log


def test_bug_7_cancel_stops_the_children_and_the_next_job_runs(
    runner: JobRunner, tmp_path: Path
) -> None:
    file = tmp_path / "growing.txt"
    first = runner.add(python(PARENT_AND_CHILD, file))
    skipped = runner.add(python("print('skipped')"))
    last = runner.add(python("print('last')"))
    wait_for(file.exists)
    assert [job.state for job in runner.jobs] == [State.RUNNING, State.WAITING, State.WAITING]

    runner.cancel(skipped)
    runner.cancel(first)

    assert last.ended.wait(30)
    assert [job.state for job in runner.jobs] == [
        State.CANCELLED,
        State.CANCELLED,
        State.FINISHED,
    ]
    assert_not_growing(file)
    runner.cancel(last)
    assert last.state is State.FINISHED


def test_closing_the_app_stops_the_job(tmp_path: Path) -> None:
    file = tmp_path / "growing.txt"
    app = f"""
import pathlib, sys, time
from autosleap.jobs import Job, JobRunner
runner = JobRunner(pathlib.Path({str(tmp_path)!r}))
runner.add(Job([sys.executable, "-c", {PARENT_AND_CHILD!r}, {str(file)!r}]))
while not pathlib.Path({str(file)!r}).exists(): time.sleep(0.05)
"""
    subprocess.run([sys.executable, "-c", app], check=True, timeout=60)
    assert_not_growing(file)


def test_much_output_and_other_alphabets(runner: JobRunner) -> None:
    job = runner.add(python("for i in range(50_000): print('Mäuse 小鼠', i)"))
    assert job.ended.wait(60)
    assert job.state is State.FINISHED
    assert job.lines[-1] == "Mäuse 小鼠 49999"
    assert "Mäuse 小鼠 0\n" in job.log.read_text(encoding="utf-8")


def test_crash_without_a_message(runner: JobRunner) -> None:
    job = runner.add(python("import os; os._exit(3)"))
    assert job.ended.wait(30)
    assert (job.state, job.reason) == (State.FAILED, "The command stopped with exit code 3")


def test_program_that_is_missing_does_not_stop_the_queue(runner: JobRunner) -> None:
    missing = runner.add(Job(["no-such-program"]))
    broken = runner.add(python("", folder=Path(sys.executable)))
    last = runner.add(python(""))
    assert last.ended.wait(30)
    assert (missing.state, missing.reason) == (State.FAILED, "no-such-program is not installed")
    assert broken.state is State.FAILED
    assert last.state is State.FINISHED


def test_prediction_shows_progress(runner: JobRunner, sleap_samples: Path, tmp_path: Path) -> None:
    output = tmp_path / "new folder" / "robot.slp"
    values = {
        "data_path": sleap_samples / "datasets" / "small_robot.mp4",
        "model_paths": [sleap_samples / "legacy_models" / "minimal_robot.UNet.single_instance"],
        "output_path": output,
        "device": "cpu",
        "frames": "0-19",
        "gui": True,
    }
    job = runner.add(Job(load_commands()["predict"].arguments(values), outputs=[output]))
    assert job.ended.wait(300)
    assert (job.state, job.reason) == (State.FINISHED, "")
    assert (job.progress.done, job.progress.total) == (20, 20)


def test_secret_with_a_colour_code_inside_is_hidden(runner: JobRunner) -> None:
    code = (
        r"print('key abc\x1b[91mdef123\x1b[0m \x1b]8;;https://example.org\x1b\\link\x1b]8;;\x1b\\')"
    )
    job = runner.add(python(code, secrets=["abcdef123"]))
    assert job.ended.wait(30)
    assert list(job.lines) == ["key *** link"]


def test_short_secret_is_hidden_in_the_shown_command() -> None:
    values = {"data_path": "https://example.org/a.slp", "headers": '{"X-Key": "abc"}'}
    command = load_commands()["predict"]
    job = Job(command.arguments(values), secrets=command.secrets(values))
    assert "--headers ***" in job.shown
    assert "abc" not in job.shown


def test_secret_in_a_sleap_error_is_hidden(runner: JobRunner, sleap_samples: Path) -> None:
    """SLEAP repeats headers it can't read, so its output needs masking too."""
    token = "abcdef0123456789" * 20
    values = {
        "data_path": "https://127.0.0.1:9/a.slp",
        "model_paths": [sleap_samples / "legacy_models" / "minimal_robot.UNet.single_instance"],
        "headers": f"Authorization: Bearer {token}",
        "gui": True,
    }
    command = load_commands()["predict"]
    job = runner.add(Job(command.arguments(values), secrets=command.secrets(values)))
    assert job.ended.wait(300)
    assert job.state is State.FAILED
    seen = "\n".join((job.shown, job.reason, *job.lines, job.log.read_text(encoding="utf-8")))
    assert "--headers must be a JSON object" in seen
    assert "abcdef0123456789" not in seen
