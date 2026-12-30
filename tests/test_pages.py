"""The pages, used as a person would, with real runs. No browser needed."""

import asyncio
import json
import shutil
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from nicegui import ui
from nicegui.testing.user import User
from nicegui.testing.user_simulation import user_simulation

from autosleap.jobs import State
from autosleap.library import Library
from autosleap.pages import register
from autosleap.session import Session

FLIES = "centered_pair_small.mp4"
SHORT = {"frames": "0-7", "device": "cpu"}
MODEL_BOX = "model flies"
RUN = f"run {FLIES} flies"


@pytest.fixture
def data(sleap_samples: Path, tmp_path: Path) -> Path:
    """A data folder with one model, and one video that is chosen."""
    parts = ("centroid", "centered_instance")
    folders = [sleap_samples / f"model_ckpts/minimal_instance_{part}" for part in parts]
    Library(tmp_path / "data" / "models").add(folders, "flies")
    (tmp_path / "videos").mkdir()
    shutil.copy(sleap_samples / "datasets" / FLIES, tmp_path / "videos")
    settings = {
        "library": str(tmp_path / "data" / "models"),
        "videos": [str(tmp_path / "videos" / FLIES)],
        "options": SHORT,
    }
    (tmp_path / "data" / "settings.json").write_text(json.dumps(settings))
    return tmp_path / "data"


@asynccontextmanager
async def opened(data: Path):
    """The window with this data folder, without its guard, which test_window.py tests."""
    async with user_simulation() as user:
        session = Session(data)
        register(session)
        try:
            await until(lambda: session.models)
            yield user, session
        finally:
            await asyncio.to_thread(session.close)


async def until(condition, seconds: float = 240) -> None:
    for _ in range(int(seconds * 20)):
        if condition():
            return
        await asyncio.sleep(0.05)
    raise AssertionError("took too long")


def is_on(user: User, text: str) -> bool:
    """Whether the button with this text can be pressed."""
    (found,) = user.find(kind=ui.button, content=text).elements
    return found.enabled


def test_bug_1_a_run_from_the_window_gives_results(data: Path) -> None:
    async def use() -> None:
        async with opened(data) as (user, session):
            await user.open("/")
            await user.should_see(FLIES)
            user.find(marker=MODEL_BOX).click()
            await user.should_see("Start 1 run", retries=20)
            user.find("Start 1 run").click()
            await until(lambda: session.tasks and not session.busy)
            await user.should_see("8 frames, ", retries=20)
            await user.should_see("1 done")
            files = {file.suffix for file in (data.parent / "videos" / "tracked").iterdir()}
            assert files == {".slp", ".h5", ".mp4"}

            # Again: it asks first, and says where the results are from.
            await user.should_see("Start 1 run", retries=20)
            user.find("Start 1 run").click()
            await user.should_see("1 run already has results", retries=40)
            await user.should_see("from this model")
            user.find("Skip them").click()
            await user.should_see("The existing results were kept", retries=40)

    asyncio.run(use())


def test_bug_7_run_is_locked_and_cancel_works(data: Path) -> None:
    async def use() -> None:
        async with opened(data) as (user, session):
            session.set_option("frames", None)
            session.tick_model("flies", True)
            await user.open("/")
            user.find("Start 1 run").click()
            await until(lambda: session.tasks and session.tasks[0].job)
            await user.should_see("Running", retries=20)
            assert not is_on(user, "Running")
            (box,) = user.find(marker=MODEL_BOX).elements
            assert not box.enabled

            user.find("Cancel").click()
            await until(lambda: not session.busy)
            await user.should_see("Nothing new was saved", retries=20)
            assert session.tasks[0].outcome[0] is State.CANCELLED
            await user.should_see("Start 1 run", retries=20)
            assert is_on(user, "Start 1 run")
            (box,) = user.find(marker=MODEL_BOX).elements
            assert box.enabled

    asyncio.run(use())


def test_tabs_show_the_same_and_jobs_has_the_log(data: Path) -> None:
    async def use() -> None:
        async with opened(data) as (user, session):
            session.tick_model("flies", True)
            await user.open("/")
            user.find("Start 1 run").click()
            await until(lambda: session.tasks and not session.busy)
            # Loading the page again is a new client, like a second tab.
            await user.open("/jobs")
            await user.should_see(FLIES)
            await user.should_see("Loaded inference model")
            await user.should_see("Finished 1")
            user.find("Failed 0").click()
            await user.should_see("No jobs here")

    asyncio.run(use())


def test_options_that_are_empty_are_left_to_the_model(data: Path) -> None:
    async def use() -> None:
        async with opened(data) as (user, session):
            session.set_option("max_instances", 2)
            await user.open("/")
            await user.should_see("--max_instances 2")
            user.find("Clear these").click()
            await user.should_not_see("--max_instances")
            user.find(marker="batch_size").type("8")
            await until(lambda: session.options.get("batch_size") == 8)
            user.find(marker="batch_size").clear()
            await until(lambda: "batch_size" not in session.options)
            user.find(marker="peak_threshold").type("much")
            (field,) = user.find(marker="peak_threshold").elements
            await until(lambda: field.error == "Type a number", seconds=10)
            assert session.options == SHORT

    asyncio.run(use())


def test_says_what_is_wrong(data: Path) -> None:
    async def use() -> None:
        async with opened(data) as (user, session):
            session.tick_model("flies", True)
            await until(lambda: session.details)  # it isn't being read any more
            (data.parent / "videos" / FLIES).unlink()
            await user.open("/")
            user.find("Start 1 run").click()
            await user.should_see(f"Not found any more: {FLIES}", retries=20)
            assert not session.busy

    asyncio.run(use())
