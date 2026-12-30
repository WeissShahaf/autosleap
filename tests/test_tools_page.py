"""The Tools page, used as a person would, with real commands."""

import asyncio
import json
import shutil
from pathlib import Path

import pytest
from helpers import opened, until
from nicegui import ui
from nicegui.testing.user import User

from autosleap import pages
from autosleap.commands import load_commands
from autosleap.jobs import State

FLIES = "centered_pair_small.mp4"


@pytest.fixture
def data(tmp_path: Path) -> Path:
    (tmp_path / "data").mkdir()
    return tmp_path / "data"


async def show(user: User, session, name: str) -> None:
    await until(lambda: session.commands)
    await user.open(f"/tools?command={name}")


def test_every_command_has_a_form_with_every_option(data: Path) -> None:
    commands = load_commands()

    async def use() -> None:
        async with opened(data) as (user, session):
            for command in commands.values():
                await show(user, session, command.name)
                await user.should_see(f"command-{command.name}")
                for field in command.fields:
                    user.find(marker=field.name)
            user.find(marker="find command").type("identity")
            await user.should_see("command-eval-tracking")
            await user.should_not_see("command-trim")

    assert len(commands) == 27
    asyncio.run(use())


def test_trim_asks_for_a_folder_and_before_it_replaces(sleap_samples: Path, data: Path) -> None:
    video = Path(shutil.copy(sleap_samples / "datasets" / FLIES, data.parent))
    result = data.parent / "results" / "centered_pair_small.trim.mp4"

    async def start(user: User) -> None:
        user.find(content="Run", kind=ui.button).click()
        await user.should_see("The result will be called centered_pair_small.trim.mp4.")
        user.find(marker="path").type(str(result.parent))
        with user.scope(kind=ui.dialog):
            user.find(content="Run", kind=ui.button).click()

    async def use() -> None:
        async with opened(data) as (user, session):
            await show(user, session, "trim")
            await user.should_see("Still needed: Input")
            user.find(marker="input_opt").type(str(video))
            user.find(marker="start_frame").type("3")
            user.find(marker="end_frame").type("x")
            await user.should_see("Correct the fields marked in red first")
            user.find(marker="end_frame").clear().type("9")
            await user.should_see("--start 3 --end 9")
            await start(user)
            await until(lambda: "trim" in session.tool_jobs)
            job = session.tool_jobs["trim"]
            await until(job.ended.is_set)
            assert (job.state, job.reason) == (State.FINISHED, "")
            await user.should_see("Done", retries=20)
            first = result.stat().st_mtime_ns

            await start(user)
            await user.should_see("Replace what is there?", retries=20)
            await user.should_see(str(result))
            user.find("Keep them").click()
            assert session.tool_jobs["trim"] is job
            assert result.stat().st_mtime_ns == first

    asyncio.run(use())


def test_secrets_are_not_shown_or_saved(data: Path) -> None:
    async def use() -> None:
        async with opened(data) as (user, session):
            await show(user, session, "predict")
            user.find(marker="headers").type('{"Authorization": "Bearer abcdefgh12345"}')
            await user.should_see("--headers ***")
            user.find(marker="batch_size").type("x")
            await user.should_see("Correct the fields marked in red first")
            user.find(marker="find option").type("threshold")
            await user.should_not_see("Correct the fields marked in red first")
            await user.should_see(marker="peak_threshold")
            await user.should_not_see(marker="headers")
            session.save()
            assert "abcdefgh12345" not in session.file.read_text(encoding="utf-8")

    asyncio.run(use())


def test_settings_file_for_training_can_be_changed(sleap_samples: Path, data: Path) -> None:
    source = sleap_samples / "model_ckpts/minimal_instance_bottomup/training_config.yaml"
    config = Path(shutil.copy(source, data.parent / "config.yaml"))
    before = config.read_text(encoding="utf-8")

    async def use() -> None:
        async with opened(data) as (user, session):
            await show(user, session, "train")
            user.find(marker="config").type(str(config))
            user.find("Change the settings file").click()
            await user.should_see("Settings for training", retries=20)
            user.find(marker="settings text").clear().type("not: [valid")
            user.find(marker="settings path").clear().type(str(data.parent / "new.yaml"))
            user.find(content="Save", kind=ui.button).click()
            (path,) = user.find(marker="settings path").elements
            await until(lambda: "isn't a valid settings file" in (path.error or ""), seconds=10)
            user.find(marker="settings text").clear().type("a: 1")
            user.find(marker="settings path").clear().type(str(config))
            user.find(content="Save", kind=ui.button).click()
            await user.should_see("Replace the file", retries=20)
            assert config.read_text(encoding="utf-8") == before
            user.find("Replace the file").click()
            await until(lambda: config.read_text(encoding="utf-8") == "a: 1", seconds=10)

    asyncio.run(use())


def test_label_is_not_a_job(data: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    opened_apart = []
    # Not by the module's name, because NiceGUI loads modules again for every test.
    names = pages.ToolsPage.launch.__globals__
    monkeypatch.setitem(names, "open_apart", lambda arguments, logs: opened_apart.append(arguments))

    async def use() -> None:
        async with opened(data) as (user, session):
            await show(user, session, "label")
            user.find("Open SLEAP").click()
            await until(lambda: opened_apart, seconds=10)
            assert opened_apart == [["sleap", "label"]]
            assert session.runner.jobs == []

    asyncio.run(use())


def test_config_makes_a_settings_file(sleap_samples: Path, data: Path) -> None:
    labels = Path(shutil.copy(sleap_samples / "datasets/minimal_instance.pkg.slp", data.parent))

    async def use() -> None:
        async with opened(data) as (user, session):
            await show(user, session, "config")
            session.tool_values["config"] |= {
                "slp_path": str(labels),
                "output": str(data.parent / "made.yaml"),
            }
            await show(user, session, "config")
            await user.should_see("--auto")
            user.find(content="Run", kind=ui.button).click()
            await until(lambda: "config" in session.tool_jobs)
            job = session.tool_jobs["config"]
            await until(job.ended.is_set)
            assert job.state is State.FINISHED, job.reason
            assert list(data.parent.glob("made*.yaml"))
            assert json.loads(json.dumps(job.shown)).startswith("sleap-nn config")

    asyncio.run(use())
