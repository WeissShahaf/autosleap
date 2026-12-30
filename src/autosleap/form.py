"""A form for one SLEAP command, built from the options that SLEAP itself declares."""

import re
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

from nicegui import Client, run, ui

from autosleap.chooser import choose
from autosleap.commands import URL, Command, Field
from autosleap.look import tell
from autosleap.tools import is_needed, label, unavailable

MARKUP = re.compile(r"\[/?(?:bold|dim|italic|cyan|green|yellow|red)[^\]]*\]")
NUMBERS = {"integer": int, "integer range": int, "float": float, "float range": float}
PAIR = "|"  # can't be in a Windows path
MANY = 20  # options, before there is a field to search them
OTHER = "Tracking"
# `sleap predict` has too many options for one list. What isn't here is about tracking.
GROUPS = {
    "Files and output": """data_path model_paths headers stream_mode output_path output_format embed
        save_embeddings overlay_path gui stream_to_file write_interval restore_source_videos""",
    "Model and computer": """device batch_size runtime backbone_ckpt_path head_ckpt_path max_height
        max_width input_scale anchor_part crop_size paf_workers cpu_workers ensure_rgb
        ensure_grayscale queue_maxsize""",
    "Frames": """only_labeled_frames only_suggested_frames exclude_user_labeled
        only_predicted_frames no_empty_frames video_index video_dataset video_input_format frames""",
    "Detection": """centroid_only centroid_output max_instances integral_patch_size
        max_edge_length_ratio dist_penalty_weight n_points min_instance_peaks min_line_scores
        bbox_nms_iou centroid_peak_threshold integral_refinement peak_threshold
        peak_conf_threshold""",
    "Filtering": """filter_overlapping filter_overlapping_method filter_overlapping_threshold
        filter_min_visible_nodes filter_min_visible_node_fraction filter_min_mean_node_score
        filter_min_instance_score filter_min_centroid_distance""",
    "Masks": """fg_threshold min_mask_area center_nms_kernel mask_cleanup mask_cleanup_radius
        distance_gate_alpha merge_fragments merge_method merge_thresholds merge_w_valley
        merge_w_offset merge_dilate mask_output full_res_masks polygon_epsilon mask_backend
        sam_checkpoint sam_model_type sam_prompt_mode sam_anchor_ind sam_disjointify_masks
        sam3_model_id""",
}


def group_of(command: Command, field: Field) -> str:
    """The heading that a field is under."""
    if command.name != "predict":
        return "Options"
    return next((name for name, fields in GROUPS.items() if field.name in fields.split()), OTHER)


def summary(command: Command) -> str:
    """The first sentence of SLEAP's own explanation."""
    text = _plain(command.help.strip().split("\n\n")[0])
    return text.removeprefix("(Legacy) ")


def to_text(field: Field, value: Any) -> str:
    """A value as it is typed in the form."""
    if value in (None, "", [], ()):
        return ""
    if field.values == 2:
        return "\n".join(f" {PAIR} ".join(map(str, pair)) for pair in value)
    if isinstance(value, (list, tuple)):
        return ("\n" if _is_list(field) else ",").join(map(str, value))
    return str(value)


def from_text(field: Field, text: str) -> Any:
    """What was typed, as the command takes it. None if it is empty."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        return None
    if field.values == 2:
        pairs = [[part.strip() for part in line.split(PAIR)] for line in lines]
        if any(len(pair) != 2 or not all(pair) for pair in pairs):
            raise ValueError(f"Type two values on each line, with {PAIR} between them")
        return pairs
    values = [_one(field, line) for line in lines]
    return values if _is_list(field) else values[0]


class Form:
    """The fields of a command. `values` holds what was filled in, by the name of the field."""

    def __init__(
        self,
        command: Command,
        values: dict[str, Any],
        changed: Callable[[], None],
        extra: Callable[[Field], None] = lambda field: None,
    ) -> None:
        self.command, self.values, self.changed, self.extra = command, values, changed, extra
        self.wrong: set[str] = set()  # fields with something that can't be right
        self.client: Client = ui.context.client
        self.search = ""
        if len(command.fields) > MANY:
            with ui.column().classes("w-full gap-1.5"):
                ui.label(f"Find an option among {len(command.fields)}")
                find = ui.input(placeholder="For example, threshold", on_change=self.look_for)
                find.props("outlined dense clearable aria-label='Find an option'")
                find.classes("w-full").mark("find option")
        self.groups()

    def look_for(self, event: Any) -> None:
        """Show only the options with this text."""
        self.search = (event.value or "").strip().lower()
        self.wrong.clear()  # the fields are drawn again, without what was wrong
        self.changed()
        self.groups.refresh()

    @ui.refreshable_method
    def groups(self) -> None:
        """The fields under their headings."""
        shown: dict[str, list[Field]] = {}
        for field in self.command.fields:
            text = f"{label(field)} {' '.join(field.flags)} {field.name} {field.help}".lower()
            if self.search in text:
                shown.setdefault(group_of(self.command, field), []).append(field)
        order = [*GROUPS, OTHER, "Options"]
        for number, name in enumerate(sorted(shown, key=order.index)):
            is_open = bool(self.search) or number == 0
            with ui.expansion(value=is_open).classes("w-full as-group") as group:
                with group.add_slot("header"), ui.row().classes("w-full items-center gap-2"):
                    ui.label(name).classes("as-strong")
                    ui.label(str(len(shown[name]))).classes("as-mut")
                with ui.element("div").style(
                    "display:grid;width:100%;gap:18px 20px;padding:6px 0 18px;"
                    "grid-template-columns:repeat(auto-fit,minmax(min(260px,100%),1fr))"
                ):
                    for field in shown[name]:
                        self.field(field)
        if not shown and self.command.fields:
            ui.label("No option matches. Try a shorter word.")

    def field(self, field: Field) -> None:
        """One option: its name, the place to fill it in, and SLEAP's own explanation."""
        choices, reason = unavailable(self.command, field)
        with ui.column().style("gap:6px;min-width:0"):
            name = label(field)
            needed = is_needed(self.command, field, self.values)
            if field.is_switch and field.default is not None:
                made = self.switch(field, name)
            else:
                ui.label(f"{name} (required)" if needed else name)
                if field.is_switch:
                    made = self.pick(field, {True: "Yes", False: "No"})
                elif field.choices:
                    made = self.pick(field, {item: item for item in field.choices}, choices)
                else:
                    made = self.typed(field)
            made.props["aria-label"] = name
            made.mark(field.name)
            if choices and choices >= set(field.choices):
                made.set_enabled(False)
            if text := " ".join(filter(None, [reason, _plain(field.help)])):
                with ui.label(text).classes("as-small as-clamp as-wrap"):
                    ui.tooltip(text).style("max-width:480px;font-size:13px")
            self.extra(field)

    def keep(self, field: Field, value: Any) -> None:
        """Remember a value, or forget it if it is empty."""
        self.wrong.discard(field.name)
        if value is None or value == []:
            self.values.pop(field.name, None)
        else:
            self.values[field.name] = value
        self.changed()

    def switch(self, field: Field, name: str) -> ui.checkbox:
        """A tick box. It shows what SLEAP does if nothing is changed."""
        usual = bool(field.default)

        def change(event: Any) -> None:
            self.keep(field, event.value if event.value != usual else None)

        return ui.checkbox(name, value=self.values.get(field.name, usual), on_change=change)

    def pick(self, field: Field, options: dict, gone: frozenset[str] = frozenset()) -> ui.select:
        """A list to choose from."""
        if not gone >= options.keys():
            options = {key: text for key, text in options.items() if key not in gone}
        several = field.repeatable
        usual = field.default[0] if several and field.default else field.default
        empty = "Default" if usual is None else f"Default ({options.get(usual, usual)})"
        now = self.values.get(field.name, [] if several else "")
        made = ui.select(
            options if several else {"": empty} | options,
            value=now,
            multiple=several,
            on_change=lambda event: self.keep(field, None if event.value == "" else event.value),
        )
        if several:
            made.props["placeholder"] = empty
        return made.props("outlined dense").classes("w-full")

    def typed(self, field: Field) -> ui.input | ui.textarea:
        """A field for text, a number, a path or several of them."""

        def problem(text: str | None) -> str | None:
            try:
                from_text(field, text or "")
            except ValueError as error:
                return str(error)
            return None

        def change(event: Any) -> None:
            if problem(event.value):
                self.wrong.add(field.name)
                self.changed()
            else:
                self.keep(field, from_text(field, event.value or ""))

        usual = to_text(field, field.default)
        many = _is_list(field) or field.values == 2
        hint = f"old {PAIR} new, one pair on each line" if field.values == 2 else "One on each line"
        kind = ui.textarea if many else partial(ui.input, password=field.is_secret)
        made = kind(
            value=to_text(field, self.values.get(field.name)),
            placeholder=usual or (hint if many else ""),
            on_change=change,
            validation=problem,
        )
        made.props("outlined dense hide-bottom-space" + (" autogrow" if many else "")).classes(
            "w-full"
        )
        if field.is_secret:
            made.props("autocomplete=off")
        if field.is_path:
            slot = made.add_slot("append")
            for what in ("folder",) if field.type == "directory" else ("file", "folder"):
                with slot:
                    press = ui.button(
                        "File" if what == "file" else "Folder",
                        on_click=partial(self.browse, field, made, what),
                        color=None,
                    )
                    press.props(f"flat dense no-caps aria-label='Choose a {what}'")
                    press.style("font-size:13px;min-height:32px;padding:0 6px")
        return made

    async def browse(self, field: Field, entry: Any, what: str) -> None:
        """Choose a file or folder in the computer's own window."""
        now = [line for line in (entry.value or "").splitlines() if line.strip()]
        try:
            chosen = await run.io_bound(choose, what, now[-1] if now else "")
        except OSError as error:
            tell(self.client, str(error))
            return
        if chosen:
            entry.set_value("\n".join([*now, *chosen]) if _is_list(field) else chosen[0])


def _is_list(field: Field) -> bool:
    return field.values == -1 or (field.repeatable and field.values == 1)


def _one(field: Field, text: str) -> Any:
    kind = NUMBERS.get(field.type)
    if not kind:
        return _full_path(text.strip('"')) if field.is_path else text
    try:
        value = kind(text)
    except ValueError:
        raise ValueError("Type a whole number" if kind is int else "Type a number") from None
    low, high = field.minimum, field.maximum
    if low is not None and (value < low or (field.minimum_excluded and value == low)):
        raise ValueError(f"Must be {'more than' if field.minimum_excluded else 'at least'} {low}")
    if high is not None and value > high:
        raise ValueError(f"Must be at most {high}")
    return value


def _full_path(text: str) -> str:
    # A short one would end up in the folder where AutoSLEAP was started, which nobody sees.
    if URL.match(text) or text == "auto":  # `sleap doctor` then chooses the name itself
        return text
    path = Path(text).expanduser()
    if not path.is_absolute():
        raise ValueError("Type the whole path, with its folder")
    return str(path)


def _plain(text: str) -> str:
    return " ".join(MARKUP.sub("", text).split())
