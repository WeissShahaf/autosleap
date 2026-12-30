"""The pages of the window."""

from nicegui import ui


def register() -> None:
    """Tell NiceGUI about every page."""
    ui.page("/")(batch)


def batch() -> None:
    """Choose videos and models, run them and see the results."""
    ui.label("Batch")
