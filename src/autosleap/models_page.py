"""The Models page: add models to the library, look at them, convert and remove them."""

import shlex
import subprocess
from datetime import datetime
from functools import partial
from pathlib import Path

from nicegui import run, ui

from autosleap.batch import RESERVED, BatchError, predict_arguments
from autosleap.chooser import choose
from autosleap.cli import read_options
from autosleap.library import Format, Model, Part, check_parts, fingerprint, read_part
from autosleap.look import (
    REFRESH,
    TYPES,
    WRONG,
    ask_path,
    button,
    frame,
    heading,
    size_of,
    tell,
    type_of,
    why,
)
from autosleap.session import Session

FRAMES_COMPARED = 20
HALVES = frozenset({"centroid", "centered_instance", "multi_class_topdown"})


class ModelsPage:
    """One tab with the Models page."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.client = ui.context.client
        self.name = ""  # of the model that is shown
        self.adding = False
        self.found: list[Part] = []  # the folders that were chosen for a new model
        self.drawn = self.state()
        with frame(session, "Models"):
            self.content()
        ui.timer(REFRESH, self.update)

    def state(self) -> tuple:
        """What this page depends on, except what is being typed in it."""
        session = self.session
        return (
            session.library.folder,
            list(session.models),
            session.models_read,
            session.model_work,
            dict(session.compared),
            session.busy,
        )

    def update(self) -> None:
        """Draw the page again if another tab or a job changed something."""
        now = self.state()
        if now != self.drawn and not self.adding:
            self.content.refresh()

    def current(self) -> Model | None:
        """The model that is shown: the chosen one, else the first."""
        models = self.session.models
        chosen = [model for model in models if model.name == self.name]
        return next(iter(chosen or models), None)

    @ui.refreshable_method
    def content(self) -> None:
        """The whole page below the header."""
        self.drawn = self.state()
        models = self.session.models
        with ui.row().classes("w-full items-end justify-between gap-4 mb-5"):
            heading(
                "Models",
                "AutoSLEAP keeps its own copy, so runs still work if the original folder moves.",
            )
            if models and not self.adding:
                button("Add a model", self.start_adding, main=True)
        if not self.session.models_read:
            ui.label("Reading the library").classes("as-mut")
        elif not models and not self.adding:
            self.empty()
        else:
            with ui.element("div").classes("w-full flex flex-wrap items-start gap-6"):
                if models:
                    box = ui.element("div").classes("as-panel")
                    with box.style("flex:1 1 420px;min-width:0;overflow:hidden"):
                        for model in models:
                            self.line(model)
                panel = ui.column().classes("as-panel p-6")
                with panel.style("flex:999 1 560px;min-width:0;gap:20px"):
                    if self.adding:
                        self.add_form()
                    else:
                        self.detail(self.current())
        self.place()

    def empty(self) -> None:
        """What to do first."""
        with (
            ui.column()
            .classes("as-panel w-full items-center gap-4")
            .style("padding:72px 24px;text-align:center")
        ):
            circle = ui.element("span").props("aria-hidden=true")
            circle.style("width:72px;height:72px;border-radius:50%;border:2px dashed var(--mut)")
            ui.label("No models yet").style("font-size:22px;font-weight:600")
            ui.label(
                "Choose the folder SLEAP made when it trained the model. "
                "Old UNet models and the newer format both work."
            ).classes("as-mut").style("max-width:46ch")
            button("Add a model", self.start_adding, main=True)

    def line(self, model: Model) -> None:
        """One model in the list."""
        on = not self.adding and model == self.current()
        press = ui.element("button").classes("as-row as-on" if on else "as-row")
        with press.props(f"type=button aria-pressed={str(on).lower()}").mark(f"show {model.name}"):
            with ui.column().classes("gap-0").style("flex:1;min-width:0"):
                ui.label(model.name).classes("as-strong as-wrap")
                ui.label(type_of(model)).classes("as-mut").style("font-size:14px")
            state = ui.label(_status(model)).style("font-size:14px;font-weight:500")
            state.style(f"white-space:nowrap;color:var(--{'warn' if model.problem else 'ink'})")

        def pick() -> None:
            self.name, self.adding = model.name, False
            self.content.refresh()

        press.on("click", pick)

    def detail(self, model: Model) -> None:
        """Everything about one model."""
        with ui.column().classes("gap-0"):
            ui.label(model.name).classes("as-wrap").style("font-size:22px;font-weight:600")
            text = model.problem or f"Ready to use. {_long_status(model)}"
            color = "warn" if model.problem else "ink"
            ui.label(text).classes("as-wrap").style(f"font-weight:500;color:var(--{color})")
        if model.format is Format.OLD_OTHER:
            ui.label(
                "SLEAP can read old models only if they use UNet. "
                "Train this one again with your labelled frames to use it here."
            )
        if model.parts:
            self.facts(model)
            self.texts(model)
        if model.format is Format.OLD_UNET and not model.problem:
            self.conversion(model)
        if model.converted_from:
            self.comparison(model)
        with ui.row().style("border-top:1px solid var(--line);padding-top:18px;width:100%"):
            button("Remove this model", partial(self.ask_remove, model)).set_enabled(
                not self.session.model_work
            )

    def facts(self, model: Model) -> None:
        """Where the model is from and what it finds."""
        grid = "display:grid;gap:14px;width:100%;"
        grid += "grid-template-columns:repeat(auto-fit,minmax(min(230px,100%),1fr))"
        sizes = self.session.sizes.get(model.name, [])
        with ui.element("div").style(grid):
            for number, part in enumerate(model.parts):
                with (
                    ui.column()
                    .classes("p-4")
                    .style("background:var(--bg);border-radius:6px;gap:6px;min-width:0")
                ):
                    ui.label(TYPES.get(part, part)).classes("as-strong")
                    if number < len(model.original):
                        with ui.label(Path(model.original[number]).name).classes("as-mono"):
                            ui.tooltip(f"Added from {model.original[number]}")
                    if number < len(sizes):
                        ui.label(f"{size_of(sizes[number])} of weights").classes("as-small")
        with ui.element("div").style(grid):
            for title, text in {
                "Keypoints": ", ".join(model.keypoints),
                "Added": _day(model.added),
                "Fingerprint": model.fingerprint[:10],
            }.items():
                with ui.column().classes("gap-0"):
                    ui.label(title).classes("as-strong")
                    ui.label(text).classes("as-wrap")

    def texts(self, model: Model) -> None:
        """Notes and default options, saved when you leave the field."""
        with ui.column().classes("w-full gap-1.5"):
            ui.label("Notes")
            notes = ui.input(value=model.notes, placeholder="For example, what it was trained on")
            notes.props("outlined dense aria-label=Notes").classes("w-full").mark("notes")
        with ui.column().classes("w-full gap-1.5"):
            ui.label("Default options")
            options = ui.input(
                value=subprocess.list2cmdline(predict_arguments(model.options)),
                placeholder="For example, --peak_threshold 0.3",
            )
            options.props("outlined dense aria-label='Default options'").classes("w-full")
            options.mark("options")
            ui.label("Used in every run with this model, unless Batch says otherwise.").classes(
                "as-small"
            )

        async def save_notes() -> None:
            await self.change(model, options, notes=notes.value or "")

        async def save_options() -> None:
            try:
                chosen = await run.io_bound(_options, options.value or "")
            except WRONG as error:
                options.error = why(error)
            else:
                await self.change(model, options, options=chosen)

        for field, save in ((notes, save_notes), (options, save_options)):
            field.on("blur", save)
            field.on("keydown.enter", save)

    async def change(self, model: Model, field: ui.input, **what: object) -> None:
        """Save notes or options, without drawing the fields again under the person's hands."""
        now = next((item for item in self.session.models if item.name == model.name), None)
        if now is None or all(getattr(now, key) == value for key, value in what.items()):
            return
        try:
            await run.io_bound(self.session.change_model, model.name, **what)
            self.drawn = self.state()
        except WRONG as error:
            field.error = why(error)

    def conversion(self, model: Model) -> None:
        """Offer a copy in the new format, or say that there is one."""
        copies = [other.name for other in self.session.models if other.converted_from == model.name]
        style = "border-top:1px solid var(--line);padding-top:18px;gap:12px"
        with ui.column().classes("w-full items-start").style(style):
            if copies:
                ui.label("Converted copy saved").classes("as-strong")
                ui.label(f"It is called {', '.join(copies)}.").classes("as-wrap")
                return
            ui.label(
                "This model runs as it is. Converting saves a copy in the new format "
                "and leaves the original unchanged."
            )
            with ui.column().classes("w-full gap-1.5"):
                ui.label("Name of the copy")
                name = ui.input(value=f"{model.name}-new").classes("w-full").mark("copy name")
                name.props("outlined dense aria-label='Name of the copy'")

            async def convert() -> None:
                self.name = model.name  # shown until the copy is ready, also if it was the first
                copy = (name.value or "").strip()
                if await self.work("Converting", "convert", name=model.name, new_name=copy):
                    self.name = copy
                    self.content.refresh()

            press = button("Convert to the new format", convert, main=True)
            self.show_work(press, "Converting")

    def comparison(self, model: Model) -> None:
        """Check a converted copy against the old model on a video."""
        style = "border-top:1px solid var(--line);padding-top:18px;gap:12px"
        with ui.column().classes("w-full items-start").style(style):
            ui.label(f"Converted from {model.converted_from}").classes("as-strong as-wrap")
            if result := self.session.compared.get(model.name):
                ui.label(result).classes("as-wrap")
            if model.converted_from not in [other.name for other in self.session.usable]:
                ui.label("The old model isn't in the library any more.").classes("as-mut")
                return
            videos = {str(video): video.name for video in self.session.videos}
            if not videos:
                ui.label("Add a video on the Batch page to compare the two versions.").classes(
                    "as-mut"
                )
                return
            select = ui.select(videos, value=next(iter(videos)))
            select.props("outlined dense aria-label=Video").classes("w-full")

            async def compare() -> None:
                await self.work(
                    "Comparing",
                    "compare",
                    first=model.converted_from,
                    second=model.name,
                    video=select.value,
                    frames=FRAMES_COMPARED,
                )

            press = button("Compare the two versions", compare)
            self.show_work(press, "Comparing")

    def show_work(self, press: ui.button, what: str) -> None:
        """Lock a button while a model is added, converted or compared."""
        if now := self.session.model_work:
            press.set_enabled(False)
            if now == what:
                press.set_text(f"{what}, this can take a minute")

    async def work(self, title: str, what: str, **more: object) -> bool:
        """Do something slow with a model. All tabs show that it is going on."""
        if self.session.model_work:
            return False
        try:
            await run.io_bound(self.session.work_on_models, title, what, **more)
        except WRONG as error:
            tell(self.client, why(error))
            return False
        finally:
            if not self.client.is_deleted:
                self.content.refresh()
        return True

    def ask_remove(self, model: Model) -> None:
        """Removing can't be undone, so ask."""
        size = size_of(sum(self.session.sizes.get(model.name, [])))
        with ui.dialog() as dialog, ui.card().style("width:520px").classes("gap-4 p-5"):
            ui.label(f"Remove {model.name}?").classes("as-strong as-wrap text-lg")
            ui.label(
                f"This deletes AutoSLEAP's copy of the model ({size}) for good. The folder you "
                "added it from and your results stay as they are."
            )

            async def remove() -> None:
                dialog.close()
                try:
                    await run.io_bound(self.session.remove_model, model.name)
                except WRONG as error:
                    tell(self.client, why(error))
                self.content.refresh()

            with ui.row().classes("gap-2.5"):
                button("Keep it", dialog.close, main=True)
                button("Remove it", remove)
        dialog.open()

    def start_adding(self) -> None:
        """Show the form for a new model."""
        self.adding, self.found = True, []
        self.content.refresh()

    def stop_adding(self) -> None:
        """Back to the list."""
        self.adding = False
        self.content.refresh()

    def add_form(self) -> None:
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
            button("Cancel", self.stop_adding)

    def name_form(self) -> None:
        """The last step of adding a model."""
        duplicates = ui.label().classes("as-wrap").style("font-weight:500")
        parts = check_parts([part.folder for part in self.found])[0]

        async def look_for_same() -> None:
            mark = await run.io_bound(fingerprint, parts)
            same = [model.name for model in self.session.models if model.fingerprint == mark]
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
            self.adding = False
            if await self.work("Adding", "add", folders=folders, name=title):
                self.name = title
            else:
                self.adding = True
            self.content.refresh()

        with ui.row().classes("gap-2.5"):
            button("Cancel", self.stop_adding)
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
            tell(self.client, why(error))

    def paste(self) -> None:
        """Type or paste the path of a model folder."""
        ask_path("Path of the model folder", "Use this folder", self.take)

    async def take(self, path: Path) -> None:
        """Look at a folder. It joins the half that is waiting for it, or starts anew."""
        part = await run.io_bound(read_part, path)
        waits = len(self.found) == 1 and self.found[0].type in HALVES
        other = waits and self.found[0].folder != part.folder
        self.found = [*self.found, part] if other else [part]
        self.content.refresh()

    def place(self) -> None:
        """Where the library is, and how to change that."""
        session = self.session
        with ui.row().classes("w-full items-center gap-3 mt-6"):
            ui.label("Library folder").classes("as-mut")
            ui.label(str(session.library.folder)).classes("as-mono")
            free = not session.busy and not session.model_work

            async def take(path: Path) -> None:
                await run.io_bound(session.move_library, path)
                self.content.refresh()

            def ask() -> None:
                ask_path(
                    "Folder with your models",
                    "Use this folder",
                    take,
                    "The models you have now stay where they are, and won't be in the list.",
                )

            button("Change", ask).set_enabled(free)
            if session.settings.get("library"):
                button("Use the usual folder", partial(take, None)).set_enabled(free)


def _options(text: str) -> dict:
    """The options that were typed, checked by SLEAP."""
    # Without POSIX rules, because those would swallow the backslashes in Windows paths.
    options = read_options([part.strip("\"'") for part in shlex.split(text, posix=False)])
    if wrong := sorted(RESERVED & options.keys()):
        raise BatchError(f"AutoSLEAP sets this itself: {', '.join(wrong)}")
    return options


def _status(model: Model) -> str:
    if model.problem:
        return "Needs retraining" if model.format is Format.OLD_OTHER else "Can't run"
    if model.converted_from:
        return "Converted"
    return "Ready" if model.format is Format.NEW else "Ready, old format"


def _long_status(model: Model) -> str:
    return "Old UNet format" if model.format is Format.OLD_UNET else type_of(model)


def _day(added: str) -> str:
    try:
        return datetime.fromisoformat(added).astimezone().strftime("%d.%m.%Y")
    except ValueError:
        return added


def _in_words(names: tuple[str, ...]) -> str:
    return " and ".join(filter(None, [", ".join(names[:-1]), names[-1]]))
