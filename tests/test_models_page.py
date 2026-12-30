"""The Models page, used as a person would, with SLEAP's sample models."""

import asyncio
import json
import shutil
from pathlib import Path

import pytest
from helpers import opened, until
from nicegui import ui
from nicegui.testing.user import User

from autosleap.library import Library

NEW = "model_ckpts/minimal_instance"
OLD = "legacy_models/minimal_instance.UNet.bottomup"


@pytest.fixture
def data(tmp_path: Path) -> Path:
    """An empty data folder with an empty library."""
    (tmp_path / "data").mkdir()
    settings = {"library": str(tmp_path / "models")}
    (tmp_path / "data" / "settings.json").write_text(json.dumps(settings))
    return tmp_path / "data"


async def paste(user: User, folder: Path) -> None:
    """Give the path of a folder in the window that asks for one."""
    await user.should_see("Paste a path")
    user.find("Paste a path").click()
    await user.should_see(marker="path")
    user.find(marker="path").type(str(folder))
    user.find("Use this folder").click()


def test_add_a_top_down_pair_and_remove_it(sleap_samples: Path, data: Path) -> None:
    centroid = sleap_samples / f"{NEW}_centroid"
    centered = sleap_samples / f"{NEW}_centered_instance"

    async def use() -> None:
        async with opened(data) as (user, session):
            await user.open("/models")
            await user.should_see("No models yet", retries=20)
            user.find("Add a model").click()
            await paste(user, centered)
            await user.should_see("Now choose the other half of this top-down model.", retries=40)
            await user.should_not_see("Save model")
            await paste(user, centroid)
            await user.should_see("Both halves found, and their keypoints match: A and B.")
            await user.should_see("Add only models from people you trust.")
            user.find(marker="model name").type("flies")
            user.find("Save model").click()
            await user.should_see("Ready to use. Top-down, 2 parts", retries=40)
            assert session.models[0].parts == ("centroid", "centered_instance")

            user.find("Remove this model").click()
            await user.should_see("Remove flies?")
            assert session.library.models()
            user.find("Remove it").click()
            await user.should_see("No models yet", retries=40)
            assert not session.library.models()

    asyncio.run(use())


def test_says_why_a_folder_cannot_be_used(sleap_samples: Path, data: Path) -> None:
    async def use() -> None:
        async with opened(data) as (user, session):
            Library(session.library.folder).add([sleap_samples / f"{NEW}_bottomup"], "flies")
            session.read_models()
            await user.open("/models")
            user.find("Add a model").click()
            await paste(user, data)
            await until(lambda: _error(user, "path"), seconds=10)
            assert "is not a SLEAP model" in _error(user, "path")
            user.find(marker="path").clear().type(str(sleap_samples / f"{NEW}_centroid"))
            user.find("Use this folder").click()
            await user.should_see("This is the centroid half", retries=40)
            await paste(user, sleap_samples / f"{NEW}_bottomup")
            await user.should_see("A top-down model needs one centroid", retries=40)
            await user.should_not_see("Save model")
            await paste(user, sleap_samples / f"{NEW}_bottomup")
            await user.should_see("The library already has this model, as flies.", retries=40)
            user.find(marker="model name").type("Flies")
            user.find("Save model").click()
            await until(lambda: user.notify.contains("already has a model called"), seconds=20)
            assert len(session.library.models()) == 1

    asyncio.run(use())


def test_convert_and_compare(sleap_samples: Path, data: Path, tmp_path: Path) -> None:
    video = Path(shutil.copy(sleap_samples / "datasets/centered_pair_small.mp4", tmp_path))

    async def use() -> None:
        async with opened(data) as (user, session):
            session.add_videos([video])
            await user.open("/models")
            await user.should_see("No models yet", retries=20)
            user.find("Add a model").click()
            await paste(user, sleap_samples / OLD)
            await user.should_see("Bottom-up model found, with keypoints A and B.", retries=40)
            user.find(marker="model name").type("old")
            user.find("Save model").click()
            await user.should_see("Adding the model, this can take a minute", retries=20)
            await user.should_see("Ready to use. Old UNet format", retries=1200)
            user.find("Convert to the new format").click()
            await user.should_see("Converting, this can take a minute", retries=20)
            await user.should_see("Ready to use. Old UNet format")
            await user.should_see("Converted from old", retries=1200)
            assert {model.name for model in session.models} == {"old", "old-new"}
            user.find("Compare the two versions").click()
            await user.should_see("Compared on 20 frames", retries=1200)
            await user.should_see("The largest difference between the two versions is")

    asyncio.run(use())


def test_notes_and_options_are_kept(sleap_samples: Path, data: Path) -> None:
    async def use() -> None:
        async with opened(data) as (user, session):
            Library(session.library.folder).add([sleap_samples / f"{NEW}_bottomup"], "flies")
            session.read_models()
            await user.open("/models")
            user.find(marker="notes").type("<b>Camera 1</b>").trigger("blur")
            await until(lambda: session.models[0].notes == "<b>Camera 1</b>", seconds=10)
            user.find(marker="options").type("--peak_threshold 0.3").trigger("blur")
            await until(lambda: session.models[0].options == {"peak_threshold": 0.3}, seconds=30)
            user.find(marker="options").type(" --no_such_option").trigger("blur")
            await until(lambda: _error(user, "options"), seconds=10)
            assert session.library.get("flies").options == {"peak_threshold": 0.3}

    asyncio.run(use())


def test_other_library_and_a_model_that_needs_retraining(
    sleap_samples: Path, data: Path, tmp_path: Path
) -> None:
    other = tmp_path / "shared"
    Library(other).add([sleap_samples / OLD], "leap")
    settings = other / "leap" / "bottomup" / "training_config.json"
    config = json.loads(settings.read_text(encoding="utf-8"))
    config["model"]["backbone"] |= {"unet": None, "leap": {}}
    settings.write_text(json.dumps(config), encoding="utf-8")

    async def use() -> None:
        async with opened(data) as (user, session):
            await user.open("/models")
            await user.should_see("No models yet", retries=20)
            user.find("Change").click()
            user.find(marker="path").type(str(other))
            user.find("Use this folder").click()
            await user.should_see("leap", kind=ui.label, retries=40)
            await user.should_see("Needs retraining")
            await user.should_not_see("Convert to the new format")
            assert json.loads(session.file.read_text())["library"] == str(other)

    asyncio.run(use())


def _error(user: User, marker: str) -> str:
    return next((field.error for field in user.find(marker=marker).elements if field.error), "")
