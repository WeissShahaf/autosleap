"""The Batch page: choose videos and models, run them and see the results."""

import subprocess
from functools import partial
from pathlib import Path
from typing import Any

import click
from nicegui import run, ui

from autosleap.batch import BatchError, Task, predict_arguments
from autosleap.chooser import choose
from autosleap.jobs import State
from autosleap.library import Model, ModelError
from autosleap.look import REFRESH, button, dot, frame, heading, look_of, paint, type_of
from autosleap.session import Session

DEVICES = {"": "Automatic", "cuda": "Graphics card", "mps": "Apple graphics", "cpu": "Processor"}
IN_FORM = frozenset({"frames", "batch_size", "peak_threshold", "device", "tracking"})
WRONG = (BatchError, ModelError, OSError, ValueError)


class BatchPage:
    """One tab with the Batch page. What it shows comes from the session."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.client = ui.context.client
        self.drawn = (session.changes, session.busy)
        self.waiting: list[Task] | None = None  # tasks with results, until skip or replace
        self.shown: tuple = ()
        with frame(session, "Batch"):
            with ui.row().classes("w-full items-end justify-between gap-4 mb-5"):
                heading("Batch", "Tick the videos and the models. Each circle is one run.")
                with ui.row().classes("gap-2.5"):
                    button("Add videos", partial(self.add, "videos"))
                    button("Add a folder", partial(self.add, "folder"))
                    button("Paste a path", self.paste)
            with ui.element("div").classes("w-full flex flex-wrap items-start gap-6"):
                with ui.column().classes("gap-4").style("flex:999 1 640px;min-width:0"):
                    self.table()
                    self.options()
                    self.question()
                    self.bottom()
                aside = ui.element("aside").props('aria-label="Selected run"')
                with aside.classes("as-panel").style("flex:1 1 280px;min-width:0;overflow:hidden"):
                    self.side()
        ui.timer(REFRESH, self.update)

    def update(self) -> None:
        """Bring this tab up to date with the session."""
        # The tick boxes are locked while a batch runs.
        if self.drawn != (now := (self.session.changes, self.session.busy)):
            self.drawn = now
            self.table.refresh()
        for (video, name), show in self.cells.items():
            show(video, name)
        self.show_summary()
        if self.side_state() != self.shown:
            self.side.refresh()

    async def add(self, what: str) -> None:
        """Choose videos or a folder in the computer's own window."""
        start = str(self.session.videos[-1].parent) if self.session.videos else ""
        try:
            chosen = await run.io_bound(choose, what, start)
            if chosen:
                await run.io_bound(self.session.add_videos, [Path(path) for path in chosen])
        except WRONG as error:
            self.tell(str(error))

    def paste(self) -> None:
        """Ask for the path of a video or folder."""
        with ui.dialog() as dialog, ui.card().style("width:560px"):
            field = ui.input("Path of a video or a folder").props("outlined").classes("w-full")

            async def take() -> None:
                try:
                    path = Path((field.value or "").strip().strip('"'))
                    if path == Path():
                        raise BatchError("Type or paste a path first")
                    await run.io_bound(self.session.add_videos, [path])
                    dialog.close()
                except WRONG as error:
                    field.error = str(error)

            field.on("keydown.enter", take)
            with ui.row().classes("gap-2.5"):
                button("Cancel", dialog.close)
                button("Add", take, main=True)
        dialog.open()

    @ui.refreshable_method
    def table(self) -> None:
        """Every video with every model."""
        session, self.cells = self.session, {}
        if not session.usable:
            ui.label("Add a model before you run a batch.").classes("as-panel w-full p-5")
        with (
            ui.element("div").classes("as-panel w-full").style("overflow-x:auto"),
            ui.element("table").classes("as-grid"),
        ):
            with ui.element("thead"), ui.element("tr"):
                with ui.element("th").props("scope=col").style("width:38%"):
                    ui.label("Videos").classes("as-mut p-4")
                for model in session.usable:
                    self.model_head(model)
            with ui.element("tbody"):
                for video in session.videos:
                    self.row(video)
        if not session.videos:
            ui.label("No videos yet. Add videos or a folder.").classes("as-mut")
        elif len(session.ticked) < len(session.videos):
            away = button("Take videos that aren't ticked off this list", session.forget_videos)
            away.set_enabled(not session.busy)

    def model_head(self, model: Model) -> None:
        """The tick box and name above a column."""
        with (
            ui.element("th").props("scope=col"),
            ui.row().classes("no-wrap items-start gap-1").style("padding:10px 6px"),
        ):
            tick = ui.checkbox(
                value=model in self.session.chosen,
                on_change=lambda event: self.session.tick_model(model.name, event.value),
            )
            tick.props["aria-label"] = model.name
            tick.mark(f"model {model.name}")
            tick.set_enabled(not self.session.busy)
            with ui.column().classes("gap-0 pt-2"):
                ui.label(model.name).classes("as-strong as-wrap")
                ui.label(type_of(model)).classes("as-small")

    def row(self, video: Path) -> None:
        """One video and its circles."""
        session, details = self.session, self.session.details.get(video)
        with ui.element("tr"):
            with (
                ui.element("th").props("scope=row"),
                ui.row().classes("no-wrap items-center gap-2").style("padding:10px"),
            ):
                tick = ui.checkbox(
                    value=video in session.ticked,
                    on_change=lambda event: session.tick_video(video, event.value),
                )
                tick.props["aria-label"] = video.name
                tick.mark(f"video {video.name}")
                tick.set_enabled(not session.busy)
                box = "width:56px;height:44px;border-radius:4px;flex:none;"
                if details and details.picture:
                    picture = ui.element("img").style(box + "object-fit:cover")
                    picture.props["src"], picture.props["alt"] = details.picture, ""
                else:
                    ui.element("span").style(box + "border:1px dashed var(--mut)")
                with ui.column().classes("gap-0").style("min-width:0"):
                    name = ui.label(video.name).classes("as-wrap").style("font-weight:500")
                    with name:
                        ui.tooltip(str(video))
                    ui.label(_describe(details)).classes("as-small")
            for model in session.usable:
                self.cell(video, model.name)

    def cell(self, video: Path, name: str) -> None:
        """The circle and state of one video with one model."""
        with ui.element("td") as box, ui.element("button").classes("as-row") as press:
            press.style("border:0;gap:10px;padding:10px 12px").props("type=button")
            press.mark(f"run {video.name} {name}")
            circle = dot()
            with ui.column().classes("gap-0").style("min-width:0"):
                title = ui.label().style("font-weight:500")
                sub = ui.label().classes("as-small as-wrap as-clamp")
        last: list[Any] = [None]

        def show(video: Path, name: str) -> None:
            text, more, color, ring, fill = self.cell_look(video, name)
            now = (text, more, color, ring, fill, self.session.selected == (video, name))
            if now == last[0]:
                return
            last[0] = now
            title.set_text(text)
            title.style(f"color:{color}")
            sub.set_text(more)
            circle.style(paint(ring, fill))
            box.classes(add="as-on" if now[5] else "", remove="" if now[5] else "as-on")

        def pick() -> None:
            self.session.selected = (video, name)
            self.update()

        press.on("click", pick)
        self.cells[video, name] = show
        show(video, name)

    def cell_look(self, video: Path, name: str) -> tuple[str, str, str, str, str]:
        """Title, text and colours of one circle."""
        session, task = self.session, self.session.task(video, name)
        if task:
            seen = look_of(task)
            return seen.title, seen.sub, seen.color, seen.ring, seen.fill
        if video in session.ticked and any(model.name == name for model in session.chosen):
            return "Ready to run", "", "var(--ink)", "var(--mut)", "transparent"
        return "Not selected", "", "var(--mut)", "var(--line)", "transparent"

    @ui.refreshable_method
    def options(self) -> None:
        """The options that are used most. An empty field leaves it to the model."""
        with ui.element("section").props("aria-label=Options").classes("as-panel w-full"):
            with ui.element("div").style(
                "display:grid;gap:16px;padding:18px 20px 0;"
                "grid-template-columns:repeat(auto-fit,minmax(min(150px,100%),1fr))"
            ):
                self.field("Frames", "frames", "All frames")
                self.field("Frames at once", "batch_size", "4", int)
                self.field("Peak threshold", "peak_threshold", "0.2", float)
                with ui.column().classes("gap-1.5"):
                    ui.label("Run on")
                    now = self.session.options.get("device", "")
                    ui.select(
                        DEVICES if now in DEVICES else DEVICES | {now: str(now)},
                        value=now,
                        on_change=lambda event: self.set("device", event.value or None),
                    ).props("outlined dense aria-label='Run on'").classes("w-full")
            with ui.row().classes("items-center").style("gap:4px 28px;padding:10px 12px"):
                ui.checkbox(
                    "Track identities across frames",
                    value=bool(self.session.options.get("tracking")),
                    on_change=lambda event: self.set("tracking", event.value),
                )
                for kind, text in {
                    ".h5": "Export .h5",
                    ".mp4": "Make a video with the poses",
                }.items():
                    ui.checkbox(
                        text,
                        value=kind in self.session.exports,
                        on_change=partial(self.export, kind),
                    )
            self.other_options()

    def other_options(self) -> None:
        """Options from `autosleap run` that have no field here, so they don't work unseen."""
        others = {
            name: value for name, value in self.session.options.items() if name not in IN_FORM
        }
        if not others:
            return
        with ui.row().classes("items-center gap-3 px-5 pb-4"):
            try:
                text = subprocess.list2cmdline(predict_arguments(others))
            except ValueError as error:
                text = str(error)
            ui.label("Also set in your last run:")
            ui.label(text).classes("as-mono")

            def clear() -> None:
                for name in others:
                    self.session.set_option(name, None)
                self.options.refresh()

            button("Clear these", clear)

    def field(self, label: str, name: str, empty: str, kind: type = str) -> None:
        """A field for one option."""
        with ui.column().classes("gap-1.5"):
            ui.label(label)

            def problem(text: str | None) -> str | None:
                try:
                    kind((text or "").strip() or 0)
                except ValueError:
                    return "Type a number"
                return None

            def change() -> None:
                text = str(entry.value or "").strip()
                if not problem(text):
                    self.set(name, kind(text) if text else None)

            value = self.session.options.get(name)
            entry = ui.input(
                value="" if value is None else str(value),
                placeholder=empty,
                on_change=change,
                validation=problem,
            )
            entry.props(f"outlined dense aria-label='{label}'").classes("w-full").mark(name)

    def set(self, name: str, value: Any) -> None:
        """Keep an option for the next run."""
        self.session.set_option(name, value)

    def export(self, kind: str, event: Any) -> None:
        """Choose whether to make the .h5 or the video."""
        others = [item for item in self.session.exports if item != kind]
        self.session.save(exports=[*others, kind] if event.value else others)

    @ui.refreshable_method
    def question(self) -> None:
        """What to do with results that exist already."""
        found = [task for task in self.waiting or [] if task.found]
        if not found:
            return
        panel = ui.element("section").props('role=alertdialog aria-label="Results already exist"')
        ui.run_javascript(f"getHtmlElement({panel.id}).scrollIntoView({{block: 'nearest'}})")
        with (
            panel.classes("as-panel w-full p-5").style("border:2px solid var(--ink)"),
            ui.column().classes("gap-3"),
        ):
            many = len(found) != 1
            title = f"{len(found)} runs already have results" if many else None
            ui.label(title or "1 run already has results").classes("as-strong text-lg")
            ui.label(
                "Skipping keeps the existing files. Replacing overwrites them only after the new "
                "run succeeds. It then also deletes an old .h5 or video that you no longer make."
            ).classes("as-mut")
            with ui.column().classes("gap-1").style("max-height:200px;overflow:auto"):
                for task in found:
                    ui.label(
                        f"{task.video.name} with {task.model.name}: results {task.found}"
                    ).classes("as-wrap")
            with ui.row().classes("gap-2.5"):
                button("Go back", partial(self.answer, None))
                button("Replace them", partial(self.answer, True))
                button("Skip them", partial(self.answer, False), main=True)

    def bottom(self) -> None:
        """The summary and the buttons to start and cancel."""
        with ui.row().classes("w-full items-center justify-between gap-3.5"):
            with ui.column().classes("gap-0").props("aria-live=polite"):
                self.summary = ui.label().classes("as-strong")
                ui.label(
                    "Results are saved in a tracked folder beside each video. "
                    "Each model loads once."
                ).classes("as-mut")
            with ui.row().classes("gap-2.5"):
                self.stop = button("Cancel", self.session.cancel)
                self.go = button("Start", self.start, main=True).style("min-width:130px")
        self.show_summary()

    def show_summary(self) -> None:
        """How far the batch is, or how much is chosen."""
        session = self.session
        count = len(session.ticked) * len(session.chosen)
        runs = f"{count} run" if count == 1 else f"{count} runs"
        states = [task.outcome[0] for task in session.tasks]
        ended = {state: states.count(state) for state in State if states.count(state)}
        going = ended.pop(State.WAITING, 0) + ended.pop(State.RUNNING, 0)
        words = {State.FINISHED: "done"}
        parts = [f"{number} {words.get(state, state)}" for state, number in ended.items()]
        parts += [f"{going} to go"] if going else []
        parts = ["Starting"] if session.starting else parts
        self.summary.set_text(", ".join(parts) or f"{runs} selected")
        self.go.set_text("Running" if session.busy else f"Start {runs}")
        self.go.set_enabled(not session.busy and count > 0 and self.waiting is None)
        self.stop.set_visibility(session.busy and not session.starting)

    async def start(self) -> None:
        """Look for old results, and run if there are none."""
        session = self.session
        if session.busy:
            return
        session.starting = True  # so another tab can't start at the same time
        try:
            self.waiting = await run.io_bound(session.plan)
            if not any(task.found for task in self.waiting):
                await self.launch(None)
        except click.ClickException as error:
            self.fail(error.format_message())
        except WRONG as error:
            self.fail(str(error))
        finally:
            session.starting = False
            self.question.refresh()
            self.update()

    async def answer(self, replace: bool | None) -> None:
        """Go on after the question about old results."""
        if replace is None:
            self.waiting = None
        elif self.waiting and not self.session.busy:
            self.session.starting = True
            try:
                await self.launch(replace)
            except WRONG as error:
                self.fail(str(error))
            finally:
                self.session.starting = False
        self.question.refresh()
        self.update()

    async def launch(self, replace: bool | None) -> None:
        """Start what was planned."""
        tasks, self.waiting = self.waiting or [], None
        self.question.refresh()
        await run.io_bound(self.session.start, tasks, replace)
        if tasks:
            self.session.selected = (tasks[0].video, tasks[0].model.name)

    def fail(self, reason: str) -> None:
        """Say why the batch can't start."""
        self.waiting = None
        self.tell(reason)

    def tell(self, text: str) -> None:
        """Show a message in this tab, also if the button that was pressed is gone by now."""
        with self.client:
            ui.notify(text, type="warning", multi_line=True, timeout=10_000, close_button="Close")

    def side_state(self) -> tuple:
        """What the panel at the side depends on."""
        selected = self.session.selected
        if not selected:
            return ()
        task = self.session.task(*selected)
        details = self.session.details.get(selected[0])
        poses = self.session.picture_with_poses(task) if task else None
        return (
            selected,
            look_of(task) if task else None,
            poses if poses and poses.picture else details,
        )

    @ui.refreshable_method
    def side(self) -> None:
        """More about the run that is selected."""
        self.shown = self.side_state()
        if not self.shown:
            ui.label("Select a circle to see more about that run.").classes("as-mut p-5")
            return
        (video, name), seen, details = self.shown
        if details and details.picture:
            picture = ui.element("img")
            picture.props["src"], picture.props["alt"] = details.picture, "Frame from the video"
            picture.style("display:block;width:100%;max-height:360px;object-fit:contain")
        with ui.column().classes("gap-4 p-5"):
            with ui.column().classes("gap-0"):
                ui.label(video.name).classes("as-strong as-wrap text-lg")
                ui.label(name).classes("as-mut as-wrap")
            if not seen:
                ui.label("Not run yet").style("font-weight:500")
                return
            title = seen.title if seen.title == "Failed" else f"{seen.title}. {seen.sub}"
            ui.label(title.removesuffix(". ")).style(f"color:{seen.color};font-weight:500")
            if seen.title == "Failed":
                ui.label(seen.sub).classes("as-wrap")
            self.files(self.session.task(video, name))

    def files(self, task: Task) -> None:
        """The results that were saved, and the log."""
        if task.outcome[0] in (State.FINISHED, State.SKIPPED):
            ui.label("Saved in tracked").classes("as-strong")
            for path in task.results:
                if path.exists():
                    with ui.row().classes("w-full no-wrap justify-between gap-3"):
                        ui.label(path.name).classes("as-mono")
                        size = ui.label(_size(path.stat().st_size)).classes("as-small")
                        size.style("white-space:nowrap")
        if task.job:
            button("Open the log", lambda: ui.navigate.to("/jobs"))


def _describe(details: Any) -> str:
    if details is None:
        return "Reading the video"
    if not details.frames:
        return "Length not known"
    size = f"{details.width}×{details.height}"
    return f"{details.frames} frames, {details.fps:g} fps, {size}"


def _size(count: float) -> str:
    for unit in ("bytes", "KB", "MB"):
        if count < 1024:
            return f"{count:.0f} {unit}"
        count /= 1024
    return f"{count:.1f} GB"
