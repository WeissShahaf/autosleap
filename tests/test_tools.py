"""The rules for commands from Tools: what they need, where they write, and when they stop."""

import subprocess
import sys
import time
from pathlib import Path

import pytest

from autosleap import tools
from autosleap.commands import load_commands
from autosleap.form import from_text, to_text
from autosleap.jobs import Job, JobRunner, State

COMMANDS = load_commands()


def field(command: str, name: str):
    return next(item for item in COMMANDS[command].fields if item.name == name)


def test_says_what_is_still_needed() -> None:
    assert tools.missing(COMMANDS["trim"], {}) == ["Input"]
    assert tools.missing(COMMANDS["predict"], {}) == ["Data path", "Model paths"]
    assert tools.missing(COMMANDS["train"], {}) == ["Config"]
    assert tools.missing(COMMANDS["render"], {}) == ["Input"]
    assert tools.missing(COMMANDS["render"], {"list_colors": True}) == []
    assert tools.missing(COMMANDS["system"], {}) == []


@pytest.mark.parametrize(
    ("command", "values", "name"),
    [
        ("trim", {"input_opt": "a/fly.mp4"}, "fly.trim.mp4"),
        ("trim", {"input_opt": "a/fly.slp"}, "fly.trim.slp"),
        ("fix", {"input_opt": "a/fly.pkg.slp"}, "fly.fixed.slp"),
        ("render", {"input_opt": "a/fly.slp", "lf_ind": 0}, "fly.frame.png"),
        ("render", {"images_path": "a/fly.tif"}, "fly.viz.mp4"),
        ("predict", {"data_path": "a/fly.mp4", "model_paths": ["m"]}, "fly.predictions.slp"),
        ("predict", {"data_path": "https://x.org/fly.mp4?key=1"}, "fly.predictions.slp"),
        ("export-model", {"model_paths": ["models/a.b"]}, "a.b.export"),
        ("download", {"url": "https://x.org/a/fly.slp?key=1"}, "fly.slp"),
        ("config", {"slp_path": "a/fly.slp"}, "fly_config.yaml"),
    ],
)
def test_names_the_result_in_the_folder_that_was_asked_for(
    command: str, values: dict, name: str, tmp_path: Path
) -> None:
    assert tools.needs_folder(COMMANDS[command], values)
    chosen = tools.in_folder(COMMANDS[command], values, tmp_path)
    assert str(tmp_path / name) in COMMANDS[command].arguments(chosen)
    assert not tools.needs_folder(COMMANDS[command], chosen)


def test_only_asks_for_a_folder_if_something_is_written() -> None:
    assert not tools.needs_folder(COMMANDS["fix"], {"input_opt": "a.slp", "dry_run": True})
    assert not tools.needs_folder(COMMANDS["show"], {"path_opt": "a.slp"})
    assert not tools.needs_folder(COMMANDS["trim"], {"input_opt": "a.mp4", "output_path": "b.mp4"})


def test_training_goes_to_the_folder_that_was_asked_for(tmp_path: Path) -> None:
    train, config = COMMANDS["train"], tmp_path / "config.yaml"
    config.write_text("trainer_config:\n  ckpt_dir: models\n")
    values = {"config": str(config), "overrides": ["trainer_config.max_epochs=1"]}
    assert tools.needs_folder(train, values)  # a relative folder depends on where SLEAP starts
    chosen = tools.in_folder(train, values, tmp_path / "it's new")
    assert chosen["overrides"][0] == "trainer_config.max_epochs=1"
    assert chosen["overrides"][1].endswith("/it\\'s new'")
    assert values["overrides"] == ["trainer_config.max_epochs=1"]
    assert not tools.needs_folder(train, chosen)
    config.write_text(f"trainer_config:\n  ckpt_dir: '{tmp_path.as_posix()}'\n")
    assert not tools.needs_folder(train, {"config": str(config)})


def test_finds_what_would_be_replaced(tmp_path: Path) -> None:
    for name in ("fly.mp4", "fly.trim.mp4", "all.video0.csv", "allow.csv"):
        (tmp_path / name).touch()
    (tmp_path / "full").mkdir()
    (tmp_path / "full" / "x").touch()

    def found(command: str, **values) -> list[str]:
        values = {key: str(tmp_path / value) for key, value in values.items()}
        return [path.name for path in tools.replaced(COMMANDS[command], values)]

    assert found("trim", input_opt="fly.mp4", output_path="fly.trim.mp4") == ["fly.trim.mp4"]
    assert found("trim", input_opt="fly.mp4", output_path="new.mp4") == []
    assert found("predict", data_path="fly.mp4", output_path="fly.slp") == ["fly.trim.mp4"]
    assert found("export", input_opt="a.slp", output_path="all.csv") == ["all.video0.csv"]
    planned = [tmp_path / "later.mp4"]
    values = {"input_opt": str(tmp_path / "fly.mp4"), "output_path": str(planned[0])}
    assert tools.replaced(COMMANDS["trim"], values, planned) == planned
    assert found("split", input_opt="a.slp", output_dir="full") == ["full"]
    assert found("fix", input_opt="fly.mp4", output_path="fly.mp4") == ["fly.mp4", "fly.trim.mp4"]


def test_a_file_that_a_waiting_job_makes_counts_as_there(tmp_path: Path) -> None:
    for command, values in (
        ("predict", {"data_path": "a.mp4", "model_paths": ["m"]}),
        ("export-model", {"model_paths": ["m"]}),
        ("reencode", {"input_opt": "a.mp4"}),
    ):
        chosen = tools.in_folder(COMMANDS[command], values, tmp_path / "new")
        assert tools.replaced(COMMANDS[command], chosen) == []
        job = tools.make_job(COMMANDS[command], chosen)
        assert tools.replaced(COMMANDS[command], chosen, set(job.writes)) == list(job.writes)
        agreed = tools.make_job(COMMANDS[command], chosen, agreed=True)
        assert ("--overwrite" in agreed.arguments) == (command == "reencode")


def test_a_file_made_while_the_job_waited_is_not_replaced(tmp_path: Path) -> None:
    result = tmp_path / "fly.trim.mp4"
    values = {"input_opt": str(tmp_path / "fly.mp4"), "output_path": str(result)}
    job = tools.make_job(COMMANDS["trim"], values)
    agreed = tools.make_job(COMMANDS["trim"], values, agreed=True)
    result.write_text("precious")
    runner = JobRunner(tmp_path / "data")
    runner.add(job)
    assert job.ended.wait(60)
    runner.close()
    assert (job.state, agreed.fresh) == (State.FAILED, [])
    assert "was made after you pressed Run" in job.reason
    assert result.read_text() == "precious"


def test_settings_file_goes_into_a_new_folder(sleap_samples: Path, tmp_path: Path) -> None:
    command = COMMANDS["config"]
    labels = sleap_samples / "datasets" / "minimal_instance.pkg.slp"
    values = tools.in_folder(command, {"slp_path": str(labels), "auto": True}, tmp_path / "new")
    runner = JobRunner(tmp_path / "data")
    job = runner.add(tools.make_job(command, values))
    assert job.ended.wait(120)
    runner.close()
    assert job.state is State.FINISHED, job.reason
    assert list((tmp_path / "new").glob("minimal_instance_config*.yaml"))


def test_no_folders_are_made_for_links_and_names_that_sleap_chooses() -> None:
    assert tools.written(COMMANDS["export"], {"output_path": "s3://lab/a.csv"}) == []
    assert tools.written(COMMANDS["doctor"], {"output_file": "auto"}) == []


def test_text_of_a_field_becomes_the_right_value() -> None:
    assert from_text(field("trim", "start_frame"), " 5 ") == 5
    assert from_text(field("trim", "start_frame"), " ") is None
    paths = [str(Path.home() / name) for name in ("a b.slp", "c.slp")]
    assert from_text(field("merge", "input_files"), f'{paths[0]}\n"{paths[1]}"\n') == paths
    with pytest.raises(ValueError, match="whole path"):
        from_text(field("trim", "output_path"), "out.mp4")
    assert from_text(field("trim", "output_path"), "~/a.mp4") == str(Path.home() / "a.mp4")
    pairs = from_text(field("fix", "prefix_map"), "C:/old | D:/new")
    assert pairs == [["C:/old", "D:/new"]]
    assert to_text(field("fix", "prefix_map"), pairs) == "C:/old | D:/new"
    with pytest.raises(ValueError, match="whole number"):
        from_text(field("trim", "start_frame"), "1.5")
    with pytest.raises(ValueError, match="at most 1"):
        from_text(field("render", "trail_alpha"), "2")
    with pytest.raises(ValueError, match="two values"):
        from_text(field("fix", "prefix_map"), "C:/old")


def test_config_asks_questions_unless_it_is_automatic() -> None:
    assert not tools.asks_questions(COMMANDS["config"], tools.START_VALUES["config"])
    assert tools.asks_questions(COMMANDS["config"], {"slp_path": "a.slp"})
    assert not tools.asks_questions(COMMANDS["trim"], {})


def test_mac_does_not_offer_tensorrt(monkeypatch: pytest.MonkeyPatch) -> None:
    command = COMMANDS["export-model"]
    monkeypatch.setattr(sys, "platform", "darwin")
    assert "tensorrt" in tools.unavailable(command, field("export-model", "fmt"))[0]
    monkeypatch.setattr(sys, "platform", "win32")
    assert tools.unavailable(command, field("export-model", "fmt")) == (frozenset(), "")


def test_a_window_of_its_own_stays_or_says_why_not(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(tools, "_program", lambda name: sys.executable)
    assert tools.open_apart(["python", "-c", "raise SystemExit('No screen')"], tmp_path) == (
        "No screen"
    )
    mark = tmp_path / "still here"
    code = f"import time, pathlib; time.sleep(6); pathlib.Path({str(mark)!r}).touch()"
    assert tools.open_apart(["python", "-c", code], tmp_path) == ""
    assert not mark.exists()
    _until(mark.exists)


def test_a_command_stops_when_autosleap_is_killed(tmp_path: Path) -> None:
    beat = tmp_path / "beat"
    command = f"import time\nwhile True:\n open({str(beat)!r}, 'a').write('x'); time.sleep(0.1)"
    app = (
        "import sys, time; from pathlib import Path; from autosleap.jobs import Job, JobRunner\n"
        f"JobRunner(Path({str(tmp_path)!r})).add(Job(['python', '-c', {command!r}]))\n"
        "time.sleep(600)"
    )
    killed = subprocess.Popen([sys.executable, "-c", app])
    try:
        _until(beat.exists)
    finally:
        _kill(killed)

    def is_quiet() -> bool:
        size = beat.stat().st_size
        time.sleep(1)
        return beat.stat().st_size == size

    _until(is_quiet)


def test_exit_code_and_output_come_through(tmp_path: Path) -> None:
    runner = JobRunner(tmp_path)
    job = runner.add(Job(["python", "-c", "print('hello'); raise SystemExit(3)"]))
    assert job.ended.wait(60)
    runner.close()
    assert (job.state, list(job.lines)) == (State.FAILED, ["hello"])


def _until(condition, seconds: float = 60) -> None:
    end = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < end, "took too long"
        time.sleep(0.1)


def _kill(process: subprocess.Popen) -> None:
    """Only AutoSLEAP itself, as the Task Manager does, not what it started."""
    if sys.platform == "win32":  # a virtual environment starts Python in a second process
        import psutil

        for child in psutil.Process(process.pid).children():
            child.kill()
    process.kill()
    process.wait()
