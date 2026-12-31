"""The Tools page: every SLEAP command with all its options."""

import os
import subprocess
import uuid
from pathlib import Path
from typing import Any

import yaml
from nicegui import run, ui

from autosleap.commands import Command, Field, hide
from autosleap.form import Form, summary
from autosleap.look import (
    REFRESH,
    WRONG,
    ask_path,
    button,
    frame,
    heading,
    look,
    open_once,
    tell,
    why,
)
from autosleap.session import Session
from autosleap.tools import (
    asks_questions,
    in_folder,
    make_job,
    missing,
    needs_folder,
    open_apart,
    open_terminal,
    replaced,
    result_name,
)

ABOUT = {
    "label": "Labelling opens in SLEAP’s own window. It stays open if you close AutoSLEAP.",
    "system": "This command has no options.",
    "train": "Choose a settings file here. You can change it with the button below the field. "
    "Overrides are single settings that win over the file, such as "
    "trainer_config.max_epochs=50, one on each line.",
    "config": "Runs in automatic mode here, or asks its questions in a terminal.",
}
LARGEST_FILE = 2_000_000  # bytes, for the editor


class ToolsPage:
    """One tab with the Tools page."""

    def __init__(self, session: Session, name: str = "") -> None:
        self.session = session
        self.client = ui.context.client
        self.name = name
        self.search = ""
        with frame(session, "Tools"):
            with ui.element("div").classes("mb-5"):
                heading(
                    "Tools",
                    "Every command of sleap, sleap-io and sleap-nn, with all its options.",
                )
            self.content()
        ui.timer(REFRESH, self.update)

    @property
    def command(self) -> Command:
        """The command that is shown."""
        commands = self.session.commands
        return commands.get(self.name) or commands.get("label") or next(iter(commands.values()))

    @property
    def values(self) -> dict[str, Any]:
        """What was filled in for this command. All tabs share it."""
        return self.session.tool_values[self.command.name]

    def update(self) -> None:
        """Show how the last job of this command is doing."""
        if self.drawn != bool(self.session.commands):
            self.content.refresh()
        elif self.drawn:
            self.show_job()

    @ui.refreshable_method
    def content(self) -> None:
        """The list of commands, and the one that is chosen."""
        self.drawn = bool(self.session.commands)
        if not self.drawn:
            ui.label("Reading SLEAP's commands").classes("as-mut")
            return
        with ui.element("div").classes("w-full flex flex-wrap items-start gap-6"):
            with ui.column().style("flex:1 1 340px;min-width:0;gap:12px"):
                with ui.column().classes("w-full gap-1.5"):
                    ui.label("Find a command")
                    find = ui.input(placeholder="For example, trim", on_change=self.look_for)
                    find.props("outlined dense clearable aria-label='Find a command'")
                    find.classes("w-full").mark("find command")
                self.names()
            with ui.column().classes("as-panel p-6").style("flex:999 1 620px;min-width:0;gap:18px"):
                self.tool()

    def look_for(self, event: Any) -> None:
        """Show only the commands with this text."""
        self.search = (event.value or "").strip().lower()
        self.names.refresh()

    @ui.refreshable_method
    def names(self) -> None:
        """All commands, or those that match."""
        with ui.element("div").classes("as-panel w-full as-list"):
            shown = 0
            for command in self.session.commands.values():
                if self.search in f"{command.program} {command.name} {summary(command)}".lower():
                    self.line(command)
                    shown += 1
            if not shown:
                ui.label("No command matches. Try a shorter word.").classes("p-5")

    def line(self, command: Command) -> None:
        """One command in the list."""
        on = command is self.command
        press = ui.element("button").classes("as-row as-on" if on else "as-row")
        press.props(f"type=button aria-pressed={str(on).lower()}").mark(f"command-{command.name}")
        with press.style("min-height:58px;padding:9px 16px"), ui.column().classes("gap-0"):
            with ui.row().classes("items-baseline gap-1.5"):
                ui.label(command.name).classes("as-strong")
                ui.label(command.program).classes("as-small")
            ui.label(summary(command)).classes("as-mut").style("font-size:14px")

        def pick() -> None:
            self.name = command.name
            self.names.refresh()
            self.tool.refresh()

        press.on("click", pick)

    @ui.refreshable_method
    def tool(self) -> None:
        """The form of the command, and the button to run it."""
        command = self.command
        with ui.column().classes("gap-0"):
            ui.label(command.name).style("font-size:22px;font-weight:600")
            ui.label(summary(command)).classes("as-mut")
        if text := ABOUT.get(command.name):
            ui.label(text)
        self.form = Form(command, self.values, self.show_command, self.beside)
        style = "border-top:1px solid var(--line);padding-top:18px;gap:12px"
        with ui.column().classes("w-full").style(style):
            ui.label("Exact command").classes("as-strong")
            self.exact = ui.label().classes("as-mono w-full")
            self.exact.style("background:var(--bg);border-radius:6px;padding:14px")
            with ui.row().classes("items-center gap-3.5"):
                self.go = button(
                    "Open SLEAP" if command.name == "label" else "Run", self.run, main=True
                )
                self.terminal = None
                if command.name == "config":
                    self.terminal = button("Open in a terminal", self.run_in_terminal)
                self.need = ui.label().classes("as-mut")
            with ui.row().classes("items-center gap-3.5") as self.last:
                self.state = ui.label().classes("as-wrap").style("font-weight:500")
                button("Open the log", lambda: ui.navigate.to("/jobs"))
        self.show_command()
        self.show_job()

    def beside(self, field: Field) -> None:
        """What a field has besides its place to type."""
        if (self.command.name, field.name) == ("train", "config"):
            button("Change the settings file", self.edit)

    def show_command(self) -> None:
        """The command as it will run, without secrets, and what is still missing."""
        command, values = self.command, self.values
        try:
            text = [hide(item, command.secrets(values)) for item in command.arguments(values)]
            self.exact.set_text(subprocess.list2cmdline(text))
            problem = ""
        except ValueError as error:
            problem = str(error)
        needs = missing(command, values)
        if self.form.wrong:
            problem = "Correct the fields marked in red first"
        elif needs:
            problem = f"Still needed: {', '.join(needs)}"
        if self.terminal:
            self.terminal.set_enabled(not problem)
        if not problem and asks_questions(command, values):
            problem = "Without Auto it asks questions, so open it in a terminal"
        self.need.set_text(problem)
        self.go.set_enabled(not problem)

    def show_job(self) -> None:
        """What became of the last job of this command."""
        job = self.session.tool_jobs.get(self.command.name)
        self.last.set_visibility(job is not None)
        if job:
            seen = look(job.state, job.reason, job, {})
            self.state.set_text(f"{seen.title}. {seen.sub}" if seen.sub else seen.title)
            self.state.style(f"color:{seen.color}")

    async def run(self) -> None:
        """Run the command, after asking what still has to be asked."""
        await self.prepare(self.launch)

    async def run_in_terminal(self) -> None:
        """Let the command ask its questions in a terminal."""

        async def launch(command: Command, values: dict[str, Any], agreed: bool = False) -> None:
            values = {key: value for key, value in values.items() if key != "auto"}
            folder = Path(str(values["slp_path"])).expanduser().absolute().parent
            await run.io_bound(open_terminal, command.arguments(values), folder)

        await self.prepare(launch)

    async def prepare(self, launch: Any) -> None:
        """Ask for the folder if there is none, then about files that would be replaced."""
        command, values = self.command, dict(self.values)

        async def go_on(chosen: dict[str, Any]) -> None:
            try:
                jobs = [job for job in self.session.runner.jobs if not job.ended.is_set()]
                planned = {path for job in jobs for path in job.writes}
                if old := await run.io_bound(replaced, command, chosen, planned):
                    self.ask_replace(old, command, chosen, launch)
                else:
                    await launch(command, chosen)
            except WRONG as error:
                tell(self.client, why(error))
            except subprocess.SubprocessError:
                tell(self.client, "The terminal didn't open.")

        if not await run.io_bound(needs_folder, command, values):
            await go_on(values)
            return

        async def take(folder: Path) -> None:
            if folder.exists() and not folder.is_dir():
                raise ValueError(f"{folder} is not a folder")
            await go_on(in_folder(command, values, folder.absolute()))

        name = result_name(command, values)
        note = f"The result will be called {name}." if name else "SLEAP chooses the name itself."
        with self.client:
            ask_path("Folder for the result", "Run", take, note)

    def ask_replace(
        self, old: list[Path], command: Command, values: dict[str, Any], launch: Any
    ) -> None:
        """Nothing is replaced without a yes."""
        with (
            self.client,
            ui.dialog() as dialog,
            ui.card().style("width:640px").classes("gap-4 p-5"),
        ):
            ui.label("Replace what is there?").classes("as-strong text-lg")
            ui.label("This command can replace these, and that can't be undone:")
            with ui.column().classes("gap-1").style("max-height:240px;overflow:auto"):
                for path in old:
                    more = " (a folder with files in it)" if path.is_dir() else ""
                    ui.label(f"{path}{more}").classes("as-mono")

            async def replace() -> None:
                dialog.close()
                try:
                    await launch(command, values, agreed=True)
                except WRONG as error:
                    tell(self.client, why(error))

            with ui.row().classes("gap-2.5"):
                button("Keep them", dialog.close, main=True)
                button("Replace them", replace)
        open_once(dialog)

    async def launch(self, command: Command, values: dict[str, Any], agreed: bool = False) -> None:
        """Add the command to the queue. SLEAP's own window has no place in it."""
        if command.name == "label":
            logs = self.session.data / "logs"
            with self.client:
                ui.notify("SLEAP is opening. This can take half a minute.")
            if reason := await run.io_bound(open_apart, command.arguments(values), logs):
                tell(self.client, f"SLEAP didn't open: {reason}")
            return
        job = await run.io_bound(make_job, command, values, agreed)
        self.session.tool_jobs[command.name] = self.session.runner.add(job)
        self.show_job()

    async def edit(self) -> None:
        """Change the settings file for training."""
        path = Path(str(self.values.get("config") or "")).expanduser()
        try:
            text = await run.io_bound(_read_settings, path)
        except WRONG as error:
            tell(self.client, why(error))
            return
        with (
            self.client,
            ui.dialog() as dialog,
            ui.card().style("width:900px;max-width:95vw").classes("gap-4 p-5"),
        ):
            ui.label("Settings for training").classes("as-strong text-lg")
            editor = ui.textarea(value=text).props("outlined input-style='height:55vh'")
            editor.classes("w-full as-mono").mark("settings text")
            target = ui.input("Save as", value=str(path)).props("outlined").classes("w-full")
            target.mark("settings path")
            agreed: set[str] = set()

            async def save() -> None:
                to = Path((target.value or "").strip().strip('"')).expanduser().absolute()
                try:
                    if to.exists() and str(to) not in agreed:
                        agreed.add(str(to))
                        press.set_text("Replace the file")
                        target.error = "This file exists. Press again to replace it."
                        return
                    await run.io_bound(_save_settings, to, editor.value or "")
                except WRONG as error:
                    target.error = why(error)
                    return
                self.values["config"] = str(to)
                dialog.close()
                self.tool.refresh()

            with ui.row().classes("gap-2.5"):
                button("Cancel", dialog.close)
                press = button("Save", save, main=True)
            target.on_value_change(lambda: press.set_text("Save"))
        open_once(dialog)


def _read_settings(path: Path) -> str:
    if not path.is_file():
        raise ValueError("Choose a settings file first")
    if path.stat().st_size > LARGEST_FILE:
        raise ValueError(f"{path.name} is too large to change here")
    return path.read_text(encoding="utf-8")


def _save_settings(path: Path, text: str) -> None:
    try:
        dict(yaml.safe_load(text))
    except (yaml.YAMLError, TypeError, ValueError) as error:
        raise ValueError(f"This isn't a valid settings file: {error}") from error
    temporary = path.with_name(f"{path.name}.{uuid.uuid4().hex}")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)
