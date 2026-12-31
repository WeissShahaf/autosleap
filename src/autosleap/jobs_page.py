"""The Jobs page: what waits, runs and has ended, with the logs."""

from collections.abc import Callable
from dataclasses import dataclass

from nicegui import ui

from autosleap.jobs import Job, State
from autosleap.look import REFRESH, Look, button, dot, frame, heading, look, look_of
from autosleap.session import Session

FILTERS = {
    "All": None,
    "Running": State.RUNNING,
    "Waiting": State.WAITING,
    "Finished": State.FINISHED,
    "Failed": State.FAILED,
    "Cancelled": State.CANCELLED,
}
LOG_LINES = 300


@dataclass(frozen=True)
class Entry:
    """One line of the list: a video with a model, or a command from Tools."""

    key: tuple
    title: str
    sub: str
    state: State
    look: Look
    job: Job


class JobsPage:
    """One tab with the Jobs page."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.filter = "All"
        self.key: tuple | None = None
        self.drawn: list = []
        self.log: ui.element | None = None
        with frame(session, "Jobs"):
            with ui.row().classes("w-full items-end justify-between gap-4 mb-5"):
                heading("Jobs", "One job runs at a time. If one fails, the rest carry on.")
                self.filters()
            self.content()
        ui.timer(REFRESH, self.update)

    def entries(self) -> list[Entry]:
        """Everything that was started since AutoSLEAP opened."""
        tasks = [task for task in self.session.tasks if task.job]
        batch = {id(task.job) for task in tasks}
        found = []
        for task in tasks:
            key = (str(task.video), task.model.name)
            found.append(
                Entry(
                    key, task.video.name, task.model.name, task.outcome[0], look_of(task), task.job
                )
            )
        for job in list(self.session.runner.jobs):
            if id(job) not in batch and job.input is None:
                seen = look(job.state, job.reason, job, {})
                name = " ".join(job.arguments[:2])
                found.append(Entry((id(job),), name, job.shown, job.state, seen, job))
        return found

    def update(self) -> None:
        """Bring this tab up to date. The log keeps its place when only the log grows."""
        now = [(entry.key, entry.look) for entry in self.entries()]
        if now != self.drawn:
            self.filters.refresh()
            self.content.refresh()
        elif self.log and (entry := self.current()):
            self.log.set_text(_log(entry.job))

    def visible(self) -> list[Entry]:
        """The entries that the filter lets through."""
        wanted = FILTERS[self.filter]
        return [entry for entry in self.entries() if wanted in (None, entry.state)]

    def current(self) -> Entry | None:
        """The entry whose log is shown: the chosen one, else the one that runs."""
        entries = self.visible()
        for entry in entries:
            if entry.key == self.key:
                return entry
        running = [entry for entry in entries if entry.state is State.RUNNING]
        return next(iter(running or entries), None)

    @ui.refreshable_method
    def filters(self) -> None:
        """How many there are of each state."""
        states = [entry.state for entry in self.entries()]
        with (
            ui.element("div").props("role=group aria-label=Show").classes("flex flex-wrap gap-1.5")
        ):
            for name, state in FILTERS.items():
                count = len(states) if state is None else states.count(state)
                made = button(f"{name} {count}", self.pick_filter(name))
                made.style("border-color:var(--line);padding:0 14px")
                if name == self.filter:
                    made.classes("as-on").props("aria-pressed=true")

    def pick_filter(self, name: str) -> Callable[[], None]:
        """Show only jobs in one state."""

        def pick() -> None:
            self.filter = name
            self.filters.refresh()
            self.content.refresh()

        return pick

    @ui.refreshable_method
    def content(self) -> None:
        """The list, and the entry that is chosen."""
        self.drawn = [(entry.key, entry.look) for entry in self.entries()]
        self.log = None
        entry = self.current()
        if not entry:
            with ui.column().classes("as-panel w-full items-center gap-1 px-6 py-14"):
                ui.label("No jobs here").style("font-size:20px;font-weight:600")
                ui.label("Runs from Batch and Tools appear in this list.").classes("as-mut")
            return
        with ui.element("div").classes("w-full flex flex-wrap items-start gap-6"):
            box = ui.element("div").classes("as-panel")
            with box.style("flex:1 1 460px;min-width:0;overflow:hidden"):
                for item in self.visible():
                    self.line(item, item.key == entry.key)
            with ui.column().classes("as-panel p-6").style("flex:999 1 560px;min-width:0;gap:18px"):
                self.detail(entry)

    def line(self, entry: Entry, on: bool) -> None:
        """One entry in the list."""
        press = ui.element("button").classes("as-row as-on" if on else "as-row")
        with press.props(f"type=button aria-pressed={str(on).lower()}"):
            dot(entry.look.ring, entry.look.fill)
            with ui.column().classes("gap-0").style("flex:1;min-width:0"):
                ui.label(entry.title).classes("as-wrap").style("font-weight:500")
                ui.label(entry.sub).classes("as-mut as-wrap as-clamp").style("font-size:14px")
            title = ui.label(entry.look.title)
            title.style(f"color:{entry.look.color};font-weight:500;font-size:14px")

        def pick() -> None:
            self.key = entry.key
            self.content.refresh()

        press.on("click", pick)

    def detail(self, entry: Entry) -> None:
        """How far the chosen entry is, and its log."""
        seen = entry.look
        with ui.column().classes("gap-0"):
            ui.label(entry.title).classes("as-wrap").style("font-size:20px;font-weight:600")
            ui.label(entry.sub).classes("as-mut as-wrap")
        with ui.row().classes("gap-2"):
            ui.label(seen.title).style(f"color:{seen.color};font-weight:500")
            ui.label(seen.sub).classes("as-mut as-wrap")
        if entry.state is State.RUNNING:
            bar = ui.linear_progress(seen.share or 0, show_value=False, size="10px")
            bar.props("rounded color=primary aria-label=Progress")
            if seen.share is None:  # exporting and rendering don't say how far they are
                bar.props("indeterminate")
        if entry.state in (State.RUNNING, State.WAITING):
            # The videos of a model run in one job, so they can only stop together.
            batch = any(task.job is entry.job for task in self.session.tasks)
            action = self.session.cancel if batch else lambda: self.session.runner.cancel(entry.job)
            button("Cancel this batch" if batch else "Cancel", action)
        ui.label("Log").classes("as-strong")
        self.log = ui.label(_log(entry.job)).classes("as-mono w-full").props("tabindex=0")
        self.log.style(
            "white-space:pre-wrap;background:var(--bg);border-radius:6px;padding:14px;"
            "max-height:420px;overflow:auto"
        )
        if entry.job.log:
            ui.label(f"Saved as {entry.job.log}").classes("as-small as-wrap")


def _log(job: Job) -> str:
    lines = list(job.lines)[-LOG_LINES:]
    return "\n".join(lines) or "Not started yet."
