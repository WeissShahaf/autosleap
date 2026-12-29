"""Every SLEAP command with its options, read from the installed packages."""

import re
from collections.abc import Collection, Iterator, Mapping
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, unquote, urlsplit

import click

# Commands that repeat one of `sleap`, so AutoSLEAP doesn't offer them twice.
LEFT_OUT = {
    "sleap": frozenset(),
    "sio": frozenset(
        [
            "convert",
            "embed",
            "export",
            "filenames",
            "fix",
            "merge",
            "reencode",
            "render",
            "show",
            "split",
            "transform",
            "trim",
            "unembed",
            "unsplit",
        ]
    ),
    "sleap-nn": frozenset(["eval", "export", "infer", "predict", "system", "track", "train"]),
}

# An input that can be given in two ways gets one field: the option, not the bare argument.
SAME_INPUT = {"input_arg": "input_opt", "path_arg": "path_opt", "dest": "output"}

# Paths that SLEAP declares as plain text.
TEXT_PATHS = frozenset(
    [
        "backbone_ckpt_path",
        "config",
        "config_dir",
        "data_path",
        "ground_truth_path",
        "head_ckpt_path",
        "model_paths",
        "output",
        "output_file",
        "output_path",
        "overlay_path",
        "path",
        "predicted_path",
        "sam_checkpoint",
        "save_metrics",
        "slp_path",
        "stream_to_file",
        "video_config",
        "video_paths",
    ]
)
SECRET_FIELDS = frozenset({"headers"})
SECRET_OVERRIDE = re.compile(r"(?:api_?key|token|password|secret)\w*=(.+)", re.IGNORECASE)
URL = re.compile(r"[a-z][a-z0-9+.-]+://", re.IGNORECASE)
HIDDEN = "***"


@dataclass(frozen=True)
class Field:
    """One option or argument of a command."""

    name: str
    flags: tuple[str, ...]  # empty for an argument without a flag
    off_flags: tuple[str, ...]
    type: str
    choices: tuple[str, ...]
    minimum: float | None
    maximum: float | None
    minimum_excluded: bool
    default: Any
    required: bool
    repeatable: bool
    values: int  # how many values it takes at a time, -1 for any number
    is_switch: bool
    is_path: bool
    is_secret: bool
    is_hidden: bool
    help: str

    def arguments(self, value: Any) -> list[str]:
        """The command line arguments that set this field to a value."""
        if self.is_switch:
            flags = self.flags if value else self.off_flags
            if not flags:
                raise ValueError(f"{self.name} can't be switched off")
            return [_long(flags)]
        if not self.flags:
            return [self._text(item) for item in (value if self.values == -1 else [value])]
        arguments = []
        for item in value if self.repeatable else [value]:
            parts = item if self.values > 1 else [item]
            if self.values > 1 and len(parts) != self.values:
                raise ValueError(f"{self.name} needs {self.values} values")
            arguments += [_long(self.flags), *map(self._text, parts)]
        return arguments

    def _text(self, value: Any) -> str:
        if isinstance(value, (list, tuple)):
            return ",".join(map(str, value))
        return _full_path(str(value)) if self.is_path else str(value)


@dataclass(frozen=True)
class Command:
    """One SLEAP command."""

    program: str
    name: str
    help: str
    fields: tuple[Field, ...]

    def arguments(self, values: Mapping[str, Any], explicit: Collection[str] = ()) -> list[str]:
        """The full command as a list, without empty values and values equal to the default.

        SLEAP treats a few options differently when they are given at all, even with the
        default value. Name those in `explicit` to pass them anyway.
        """
        options, positional = [], []
        for field, value in self._given(values):
            if _plain(value) == _plain(field.default) and field.name not in explicit:
                continue
            (options if field.flags else positional).extend(field.arguments(value))
        # After "--", a value that starts with a dash isn't mistaken for an option.
        return [self.program, self.name, *options, *(["--", *positional] if positional else [])]

    def secrets(self, values: Mapping[str, Any]) -> tuple[str, ...]:
        """The parts of these values that must not appear in a log or on screen."""
        found = set()
        for field, value in self._given(values):
            for text in _strings(value):
                found.update(_secret_parts(text, field.is_secret))
        found.discard("")  # hiding nothing would put *** between all letters
        return tuple(sorted(found, key=len, reverse=True))

    def _given(self, values: Mapping[str, Any]) -> Iterator[tuple[Field, Any]]:
        unknown = values.keys() - {field.name for field in self.fields}
        if unknown:
            raise ValueError(f"{self.name} has no option {', '.join(sorted(unknown))}")
        for field in self.fields:
            value = values.get(field.name)
            # 0 and False are real values, so compare with the empty ones only.
            if value is not None and value != "" and value != [] and value != ():
                yield field, value


@cache
def load_commands() -> dict[str, Command]:
    """All commands AutoSLEAP offers, by name."""
    from sleap.cli import cli as sleap
    from sleap_io.io.cli import cli as sio
    from sleap_nn.cli import cli as sleap_nn

    commands = {}
    for program, group in {"sleap": sleap, "sio": sio, "sleap-nn": sleap_nn}.items():
        context = click.Context(group)
        for name in group.list_commands(context):
            if name not in LEFT_OUT[program]:
                commands[name] = _read_command(program, name, group.get_command(context, name))
    return commands


def hide(text: str, secrets: Collection[str]) -> str:
    """Replace every secret in a text."""
    for secret in secrets:
        text = text.replace(secret, HIDDEN)
    return text


def _read_command(program: str, name: str, command: click.Command) -> Command:
    names = {param.name for param in command.params}
    fields = [_read_field(p) for p in command.params if SAME_INPUT.get(p.name) not in names]
    return Command(program, name, command.help or "", tuple(fields))


def _read_field(param: click.Parameter) -> Field:
    info = param.to_info_dict()
    kind = info["type"]
    is_option = isinstance(param, click.Option)
    return Field(
        name=param.name,
        flags=tuple(param.opts) if is_option else (),
        off_flags=tuple(param.secondary_opts),
        type=kind["name"],
        choices=tuple(kind.get("choices", ())),
        minimum=kind.get("min"),
        maximum=kind.get("max"),
        minimum_excluded=kind.get("min_open", False),
        default=info["default"],
        required=param.required,
        repeatable=info["multiple"],
        values=param.nargs,
        is_switch=info.get("is_flag", False),
        is_path=isinstance(param.type, click.Path) or param.name in TEXT_PATHS,
        is_secret=param.name in SECRET_FIELDS,
        is_hidden=info.get("hidden", False),
        help=info.get("help") or "",
    )


def _long(flags: tuple[str, ...]) -> str:
    return next((flag for flag in flags if flag.startswith("--")), flags[0])


def _full_path(value: str) -> str:
    # "auto" is a keyword of `sleap doctor --output`.
    if URL.match(value) or value == "auto":
        return value
    return str(Path(value).expanduser().absolute())


def _plain(value: Any) -> Any:
    return tuple(value) if isinstance(value, list) else value


def _strings(value: Any) -> Iterator[str]:
    if isinstance(value, (list, tuple)):
        for item in value:
            yield from _strings(item)
    else:
        yield str(value)


def _secret_parts(text: str, is_secret: bool) -> Iterator[str]:
    if is_secret:
        yield text
        # SLEAP can repeat a part of it in an error, such as only the token.
        yield from re.findall(r"[^\s\"'{}:,]{8,}", text)
    if match := SECRET_OVERRIDE.search(text):
        yield match[1]
    if URL.match(text):
        url = urlsplit(text)
        if "@" in url.netloc:
            login = url.netloc.rpartition("@")[0].strip(":")
            password = login.partition(":")[2] or login
            yield from (login, password, unquote(password))
        if url.query:
            yield url.query
            yield from (value for _, value in parse_qsl(url.query) if len(value) >= 8)
