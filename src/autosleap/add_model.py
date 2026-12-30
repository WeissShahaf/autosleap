"""The form that adds a model to the library."""

from pathlib import Path
from typing import TYPE_CHECKING

from nicegui import run, ui

from autosleap.chooser import choose
from autosleap.library import Format, Part, check_parts, fingerprint, read_part
from autosleap.look import TYPES, WRONG, ask_path, button, tell, why

if TYPE_CHECKING:
    from autosleap.models_page import ModelsPage

HALVES = frozenset({"centroid", "centered_instance", "multi_class_topdown"})


class AddForm:
    """The folders that were chosen for a new model, and what to do with them."""

    def __init__(self, page: "ModelsPage") -> None:
        self.page = page
        self.found: list[Part] = []

    def show(self) -> None:
        """Choose one folder, or two for a top-down model, and give it a name."""
        half = len(self.found) == 1 and self.found[0].type in HALVES
        with ui.column().classes("gap-0"):
            ui.label("Add a model").style("font-size:22px;font-weight:600")
            ui.label(
                "Now choose the other half of this top-down model."
                if half
                else "Choose a model folder. A top-down model has two."
            ).classes("as-mut")
        if self.found:
            with (
                ui.column()
                .classes("w-full gap-0")
                .style("border:1px solid var(--line);border-radius:6px")
            ):
                for part in self.found:
                    with ui.row().classes("w-full justify-between gap-3 px-3.5 py-3"):
                        with ui.label(part.folder.name).classes("as-mono"):
                            ui.tooltip(str(part.folder))
                        ui.label(TYPES.get(part.type, part.type)).classes("as-small")
        with ui.row().classes("gap-2.5"):
            button("Choose a folder", self.browse)
            button("Paste a path", self.paste)
        message, ready = self.verdict()
        if message:
            text = ui.label(message).props("role=status").classes("as-wrap")
            text.style(f"font-weight:500;color:var(--{'ink' if ready or half else 'warn'})")
        if ready:
            self.name_form()
        else:
            button("Cancel", self.page.stop_adding)

    def name_form(self) -> None:
        """The last step of adding a model."""
        duplicates = ui.label().classes("as-wrap").style("font-weight:500")
        parts = check_parts([part.folder for part in self.found])[0]

        async def look_for_same() -> None:
            mark = await run.io_bound(fingerprint, parts)
            same = [model.name for model in self.page.session.models if model.fingerprint == mark]
            if same:
                duplicates.set_text(f"The library already has this model, as {', '.join(same)}.")

        ui.timer(0, look_for_same, once=True)
        with ui.column().classes("w-full gap-1.5"):
            ui.label("Name")
            name = ui.input().props("outlined dense aria-label=Name").classes("w-full")
            name.mark("model name")
        ui.label(
            "Opening a model file can run code that is hidden in it. "
            "Add only models from people you trust."
        ).classes("as-mut")

        async def save() -> None:
            folders = [str(part.folder) for part in self.found]
            title = (name.value or "").strip()
            self.page.adding = None
            if await self.page.work("Adding", "add", folders=folders, name=title):
                self.page.name = title
            else:
                self.page.adding = self
            self.page.content.refresh()

        with ui.row().classes("gap-2.5"):
            button("Cancel", self.page.stop_adding)
            press = button("Save model", save, main=True)
            press.bind_enabled_from(name, "value", lambda text: bool((text or "").strip()))

    def verdict(self) -> tuple[str, bool]:
        """What was found in the chosen folders, and whether it can be saved."""
        if not self.found:
            return "", False
        names = _in_words(self.found[-1].keypoints)
        kind = TYPES.get(self.found[0].type, self.found[0].type)
        if len(self.found) == 1 and self.found[0].type in HALVES:
            return f"This is the {kind.lower()} half, with keypoints {names}.", False
        try:
            check_parts([part.folder for part in self.found])
        except WRONG as error:
            return why(error), False
        text = f"{kind} model found, with keypoints {names}."
        if len(self.found) == 2:
            text = f"Both halves found, and their keypoints match: {names}."
        if any(part.format is Format.OLD_OTHER for part in self.found):
            text += " SLEAP can't run it, because it is an old model that doesn't use UNet."
        return text, True

    async def browse(self) -> None:
        """Choose a folder in the computer's own window."""
        last = str(self.found[-1].folder.parent) if self.found else ""
        try:
            for path in await run.io_bound(choose, "folder", last):
                await self.take(Path(path))
        except WRONG as error:
            tell(self.page.client, why(error))

    def paste(self) -> None:
        """Type or paste the path of a model folder."""
        ask_path("Path of the model folder", "Use this folder", self.take)

    async def take(self, path: Path) -> None:
        """Look at a folder. It joins the half that is waiting for it, or starts anew."""
        part = await run.io_bound(read_part, path)
        waits = len(self.found) == 1 and self.found[0].type in HALVES
        other = waits and self.found[0].folder != part.folder
        self.found = [*self.found, part] if other else [part]
        self.page.content.refresh()


def _in_words(names: tuple[str, ...]) -> str:
    return " and ".join(filter(None, [", ".join(names[:-1]), names[-1]]))
