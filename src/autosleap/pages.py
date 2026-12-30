"""The pages of the window."""

from nicegui import ui

from autosleap.batch_page import BatchPage
from autosleap.jobs_page import JobsPage
from autosleap.models_page import ModelsPage
from autosleap.session import Session
from autosleap.tools_page import ToolsPage


def register(session: Session) -> None:
    """Tell NiceGUI about every page."""

    @ui.page("/")
    def batch() -> None:
        BatchPage(session)

    @ui.page("/models")
    def models() -> None:
        ModelsPage(session)

    @ui.page("/tools")
    def tools(command: str = "") -> None:
        ToolsPage(session, command)

    @ui.page("/jobs")
    def jobs() -> None:
        JobsPage(session)
