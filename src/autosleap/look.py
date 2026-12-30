"""The colours, the frame around every page, and how the state of a run looks."""

from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from importlib.metadata import version
from pathlib import Path

import click
from nicegui import Client, run, ui

from autosleap.batch import Task
from autosleap.chooser import choose
from autosleap.jobs import Job, State
from autosleap.library import Format, Model
from autosleap.session import Session

PAGES = {"Batch": "/", "Models": "/models", "Tools": "/tools", "Jobs": "/jobs"}
TYPES = {
    "single_instance": "Single instance",
    "centroid": "Centroid",
    "centered_instance": "Centered instance",
    "topdown": "Top-down, 2 parts",
    "bottomup": "Bottom-up",
    "multi_class_bottomup": "Bottom-up with identities",
    "multi_class_topdown": "Top-down with identities, 2 parts",
}
REFRESH = 0.5  # seconds
# Errors that say what the person can do. AutoSLEAP's own are all ValueErrors.
WRONG = (OSError, ValueError, click.ClickException)

CSS = """
:root{--bg:#f1f0f4;--panel:#fff;--ink:#17161b;--mut:#5a5866;--line:#d6d4de;--soft:#e6e4ec;
--blue:#0a5ea8;--warn:#a8430a;--on:#fff}
.body--dark{color-scheme:dark;--bg:#131217;--panel:#1c1b22;--ink:#f2f1f5;--mut:#aeabba;
--line:#383642;--soft:#2a2832;--blue:#7dbcf5;--warn:#f5a36b;--on:#17161b}
body,body.body--dark{--q-primary:var(--blue)!important;background:var(--bg);color:var(--ink);
font:15px/1.45 'IBM Plex Sans',system-ui,-apple-system,'Segoe UI',sans-serif}
.nicegui-content{padding:0;gap:0;align-items:stretch}
.as-head{display:flex;flex-wrap:wrap;align-items:center;gap:8px 28px;padding:12px 32px;
background:var(--panel);border-bottom:1px solid var(--line)}
.as-main{width:100%;max-width:1376px;margin:0 auto;padding:32px}
.as-panel{background:var(--panel);border:1px solid var(--line);border-radius:8px}
.as-title{font-size:30px;line-height:1.2;font-weight:600}
.as-mut{color:var(--mut)}
.as-small{color:var(--mut);font-size:13px}
.as-strong{font-weight:600}
.as-wrap{overflow-wrap:anywhere}
.as-mono{font-family:'IBM Plex Mono',ui-monospace,Consolas,monospace;font-size:13px;
overflow-wrap:anywhere}
.as-b.q-btn{min-height:44px;padding:0 18px;border-radius:6px;border:1px solid var(--ink);
background:transparent!important;color:var(--ink)!important;font-size:15px;font-weight:500}
.as-b.q-btn:before{box-shadow:none}
.as-b.as-p.q-btn{background:var(--ink)!important;color:var(--on)!important}
.as-b.as-on.q-btn{background:var(--soft)!important}
.as-row{display:flex;width:100%;min-height:76px;align-items:center;gap:14px;padding:12px 20px;
border:0;border-bottom:1px solid var(--line);background:transparent;color:inherit;font:inherit;
text-align:left;cursor:pointer}
.as-row:last-child{border-bottom:0}
.as-on{background:var(--soft)!important}
.as-clamp{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.as-list{overflow:auto;max-height:760px}
@media(max-width:1060px){.as-list{max-height:300px}}
.as-group{border-top:1px solid var(--line)}
.as-group .q-item{padding:0;min-height:52px}
.as-group .nicegui-expansion-content{padding:0}
.as-dot{width:22px;height:22px;border-radius:50%;flex:none;border:2px solid var(--mut)}
.as-grid{width:100%;min-width:760px;table-layout:fixed;border-collapse:separate;border-spacing:0}
.as-grid td,.as-grid th{text-align:left;font-weight:400;border-bottom:1px solid var(--line);
padding:0;vertical-align:middle}
.as-grid thead th{vertical-align:top}
.as-grid tbody tr:last-child>*{border-bottom:0}
.as-main :focus-visible,.as-head :focus-visible{outline:3px solid var(--blue);outline-offset:2px}
.q-field--outlined .q-field__control{border-radius:6px;background:var(--panel)}
.q-field--outlined .q-field__control:before{border-color:var(--mut)}
.q-field__native,.q-field__input{color:var(--ink)}
.q-card{background:var(--panel);color:var(--ink)}
"""


@dataclass(frozen=True)
class Look:
    """How the state of a run is shown: always in words, and with a circle."""

    title: str
    sub: str = ""
    ring: str = "var(--mut)"
    fill: str = "transparent"
    color: str = "var(--ink)"
    share: float | None = None  # of the frames that are done


def look(state: State, reason: str, job: Job | None, report: dict) -> Look:
    """The state of a run in words and colours."""
    if state is State.WAITING:
        return Look("Waiting", "Starts after the current run")
    if state is State.FINISHED:
        found = ""
        if "frames" in report:
            found = f"{report['frames']} frames, {report['detections']} detections"
        return Look("Done", found, "var(--ink)", "var(--ink)")
    if state is State.FAILED:
        return Look("Failed", reason, "var(--warn)", color="var(--warn)")
    if state is State.CANCELLED:
        return Look("Cancelled", "Nothing new was saved", color="var(--mut)")
    if state is State.SKIPPED:
        return Look("Skipped", "The existing results were kept", color="var(--mut)")
    blue = {"ring": "var(--blue)", "color": "var(--blue)"}
    progress = job.progress if job else None
    if step := report.get("step"):
        return Look(step, "This can take a while", **blue)
    if not progress or not progress.total:
        # Most commands don't say how far they are.
        return Look("Running" if job and job.input is None else "Starting", "", **blue)
    share = min(progress.done / progress.total, 1)
    text = f"{progress.done} of {progress.total} frames, {progress.rate:.1f} per second"
    fill = f"conic-gradient(var(--blue) {share:.0%}, transparent 0)"
    return Look(f"{share:.0%}", text, fill=fill, share=share, **blue)


def look_of(task: Task) -> Look:
    """The state of one video with one model."""
    state, reason = task.outcome
    if state is State.WAITING and task.job.state is State.RUNNING and not task.job.results:
        return Look("Starting", "SLEAP is loading", "var(--blue)", color="var(--blue)")
    return look(state, reason, task.job, task.report)


def type_of(model: Model) -> str:
    """The kind of model, in words."""
    text = TYPES.get(model.type, model.type)
    return text if model.format is Format.NEW else f"{text}, old format"


def button(text: str, action: Callable, main: bool = False) -> ui.button:
    """A button as in the mock-up."""
    made = ui.button(text, on_click=action, color=None).props("no-caps unelevated")
    return made.classes("as-b as-p" if main else "as-b")


def dot(ring: str = "var(--mut)", fill: str = "transparent") -> ui.element:
    """The circle that stands for one run."""
    return ui.element("span").classes("as-dot").props("aria-hidden=true").style(paint(ring, fill))


def paint(ring: str, fill: str) -> str:
    """The colours of a circle."""
    return f"border-color:{ring};background:{fill}"


@contextmanager
def frame(session: Session, here: str) -> Iterator[None]:
    """The header, and the place for a page below it."""
    ui.add_css(CSS)
    dark = ui.dark_mode(bool(session.settings.get("dark")))
    with ui.element("header").classes("as-head w-full"):
        with ui.row().classes("items-center gap-2.5 no-wrap"):
            circle = ui.element("span").props("aria-hidden=true")
            circle.style("width:24px;height:24px;border-radius:50%;background:var(--ink)")
            ui.label("AutoSLEAP").style("font-size:19px;font-weight:600")
        with ui.element("nav").props('aria-label="Pages"').classes("flex gap-1"):
            for name, address in PAGES.items():
                link = ui.link(name, address).style(
                    "display:flex;align-items:center;min-height:44px;padding:0 16px;"
                    "border-radius:6px;color:inherit;text-decoration:none"
                )
                if name == here:
                    link.classes("as-on as-strong").props("aria-current=page")
        with ui.row().classes("items-center as-mut ml-auto").style("gap:18px;font-size:14px"):
            hardware = ui.label(session.hardware)
            ui.timer(REFRESH, lambda: hardware.set_text(session.hardware))
            ui.label(f"SLEAP {version('sleap')}")

            def flip() -> None:
                dark.set_value(not dark.value)
                session.save(dark=dark.value)
                switch.set_text("Light mode" if dark.value else "Dark mode")

            switch = button("Light mode" if dark.value else "Dark mode", flip)
            switch.style("border-color:var(--line)")
    with ui.element("main").classes("as-main"):
        yield


def heading(title: str, text: str) -> None:
    """The title of a page."""
    with ui.column().classes("gap-1"):
        ui.label(title).classes("as-title").props("role=heading aria-level=1")
        ui.label(text).classes("as-mut")


def why(error: Exception) -> str:
    """The text of an error, for people."""
    return error.format_message() if isinstance(error, click.ClickException) else str(error)


def tell(client: Client, text: str) -> None:
    """Show a message in a tab, also if the button that was pressed is gone by now."""
    with client:
        ui.notify(text, type="warning", multi_line=True, timeout=10_000, close_button="Close")


def size_of(count: float) -> str:
    """Bytes in the unit that fits."""
    for unit in ("bytes", "KB", "MB"):
        if count < 1024:
            return f"{count:.1f} MB" if unit == "MB" else f"{count:.0f} {unit}"
        count /= 1024
    return f"{count:.1f} GB"


def open_once(dialog: ui.dialog) -> None:
    """Open a dialog that is gone for good when it closes."""
    dialog.on_value_change(lambda event: None if event.value else dialog.delete())
    dialog.open()


def ask_path(
    label: str,
    action: str,
    take: Callable[[Path], Awaitable[None]],
    note: str = "",
    what: str = "folder",
) -> None:
    """Ask for a path: typed, pasted, or chosen in the computer's own window."""
    with ui.dialog() as dialog, ui.card().style("width:600px").classes("gap-4 p-5"):
        field = ui.input(label).props("outlined").classes("w-full").mark("path")
        if note:
            ui.label(note).classes("as-mut")

        async def browse() -> None:
            try:
                if chosen := await run.io_bound(choose, what, field.value or ""):
                    field.set_value(chosen[0])
            except OSError as error:
                field.error = str(error)

        async def go() -> None:
            text = (field.value or "").strip().strip('"')
            if not text:
                field.error = "Type or paste a path first"
                return
            try:
                await take(Path(text).expanduser())
                dialog.close()
            except WRONG as error:
                field.error = why(error)

        field.on("keydown.enter", go)
        with ui.row().classes("gap-2.5"):
            button("Cancel", dialog.close)
            button("Browse", browse)
            button(action, go, main=True)
    open_once(dialog)
