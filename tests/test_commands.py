"""The command list matches the installed SLEAP, and the calls it builds mean what was chosen."""

import re
from pathlib import Path

import click
import pytest
from sleap.cli import cli as sleap_cli
from sleap_io.io.cli import cli as sio_cli
from sleap_nn.cli import cli as sleap_nn_cli

from autosleap.commands import LEFT_OUT, SAME_INPUT, hide, load_commands

GROUPS = {"sleap": sleap_cli, "sio": sio_cli, "sleap-nn": sleap_nn_cli}
OFFERED = {
    "sleap": "convert doctor embed eval export export-model filenames fix label merge predict "
    "reencode render show split system track train transform trim unembed unsplit",
    "sio": "apply-crops download",
    "sleap-nn": "config eval-tracking info",
}
NAMES = [(program, name) for program, names in OFFERED.items() for name in names.split()]


def click_command(program: str, name: str) -> click.Command:
    group = GROUPS[program]
    return group.get_command(click.Context(group), name)


@pytest.mark.parametrize("program", GROUPS)
def test_every_command_is_offered_or_left_out(program: str) -> None:
    installed = set(GROUPS[program].list_commands(click.Context(GROUPS[program])))
    offered = {name for name, command in load_commands().items() if command.program == program}
    assert offered == set(OFFERED[program].split())
    assert installed == offered | LEFT_OUT[program]


@pytest.mark.parametrize(("program", "name"), NAMES)
def test_every_option_has_a_field(program: str, name: str) -> None:
    fields = {field.name: field for field in load_commands()[name].fields}
    params = {param.name: param for param in click_command(program, name).params}
    merged = {param for param in params if SAME_INPUT.get(param) in params}
    assert fields.keys() == params.keys() - merged

    for key, field in fields.items():
        param = params[key]
        is_option = isinstance(param, click.Option)
        assert field.flags == (tuple(param.opts) if is_option else ())
        assert field.off_flags == tuple(param.secondary_opts)
        assert field.required == param.required
        assert field.values == param.nargs
        assert field.repeatable == (is_option and param.multiple)
        assert field.is_switch == (is_option and param.is_flag)
        assert field.is_hidden == (is_option and param.hidden)
        assert field.help == ((is_option and param.help) or "")
        assert field.choices == tuple(getattr(param.type, "choices", ()))
        assert field.minimum == getattr(param.type, "min", None)
        assert field.maximum == getattr(param.type, "max", None)
        assert field.minimum_excluded == getattr(param.type, "min_open", False)
        if "UNSET" in repr(param.default):
            assert field.default is (False if field.is_switch else None)
        else:
            assert field.default == param.default


def test_paths_and_secrets_are_recognised() -> None:
    for command in load_commands().values():
        for field in command.fields:
            looks_like_path = re.search(r"_paths?$", field.name) or re.match(
                r"(Optional |Override )?(output )?path (to|of)\b", field.help, re.IGNORECASE
            )
            if looks_like_path:
                assert field.is_path, f"{command.name} {field.name}"
            if re.search(r"header|token|password|api_?key", " ".join((field.name, *field.flags))):
                assert field.is_secret, f"{command.name} {field.name}"


def sample_value(param: click.Parameter, folder: Path):
    """A value that differs from the default and is allowed."""
    kind = param.type
    if isinstance(param, click.Option) and param.is_flag:
        return not param.default
    if isinstance(kind, click.Path) and kind.exists:
        one = folder / ("-a file.slp" if kind.file_okay else "a folder")
        if kind.file_okay:
            one.touch()
        else:
            one.mkdir(exist_ok=True)
    elif isinstance(kind, click.Choice):
        default = param.default if isinstance(param.default, tuple) else (param.default,)
        one = next((c for c in kind.choices if c not in default), kind.choices[0])
    elif kind.name.startswith("integer"):
        one = next(
            n for n in (0, 1, 2) if n != param.default and n >= (getattr(kind, "min", 0) or 0)
        )
    elif kind.name.startswith("float"):
        one = 0.75 if param.default != 0.75 else 0.5
    elif kind.name == "comma_floats":
        one = (0.5, 0.25)
    elif kind.name == "auto|float":
        one = -0.5
    elif param.name == "kf_node_indices":
        one = "0,2"
    else:
        one = "-a value"
    if param.nargs == -1:
        return [one, one]
    if param.nargs > 1:
        one = [f"{one} {number}" for number in range(param.nargs)]
    return [one] if getattr(param, "multiple", False) else one


@pytest.mark.parametrize(("program", "name"), NAMES)
def test_click_reads_back_what_was_chosen(program: str, name: str, tmp_path: Path) -> None:
    command = load_commands()[name]
    known = click_command(program, name)
    params = {param.name: param for param in known.params}
    chosen = {f.name: sample_value(params[f.name], tmp_path) for f in command.fields}

    called, subcommand, *arguments = command.arguments(chosen)
    assert (called, subcommand) == (program, name)
    parsed = known.make_context(name, arguments).params

    for field in command.fields:
        # Let click convert the chosen value itself, and compare with what it read.
        value = chosen[field.name]
        param = params[field.name]
        if field.is_path:
            values = value if isinstance(value, list) else [value]
            values = [str(Path(item).absolute()) for item in values]
            value = values if isinstance(value, list) else values[0]
        context = click.Context(known)
        assert parsed[field.name] == param.process_value(context, value), field.name


@pytest.mark.parametrize(("program", "name"), NAMES)
def test_defaults_and_empty_values_are_left_out(program: str, name: str) -> None:
    command = load_commands()[name]
    assert command.arguments({f.name: f.default for f in command.fields}) == [program, name]
    assert command.arguments({f.name: "" for f in command.fields}) == [program, name]


def test_zero_and_false_are_values() -> None:
    predict = load_commands()["predict"]
    values = {"peak_threshold": 0, "ensure_rgb": False}
    assert sorted(predict.arguments(values)[2:]) == ["--no-ensure_rgb", "--peak_threshold", "0"]


def test_default_can_be_passed_on_purpose() -> None:
    """`sleap predict` keeps saved embeddings unless it is told "none" explicitly."""
    predict = load_commands()["predict"]
    values = {"save_embeddings": "none"}
    assert predict.arguments(values)[2:] == []
    assert predict.arguments(values, explicit={"save_embeddings"})[2:] == [
        "--save_embeddings",
        "none",
    ]


def test_tracking_options() -> None:
    """The options are --tracking and --tracker; --tracking.tracker doesn't exist."""
    arguments = load_commands()["predict"].arguments({"tracking": True, "tracker": "bytetrack"})
    assert sorted(arguments[2:]) == ["--tracker", "--tracking", "bytetrack"]
    with pytest.raises(click.UsageError):
        click_command("sleap", "predict").make_context("predict", ["--tracking.tracker", "sort"])


def test_unknown_option_is_refused() -> None:
    with pytest.raises(ValueError, match="no option typo"):
        load_commands()["trim"].arguments({"typo": 1})


def test_links_and_keywords_stay_as_they_are() -> None:
    link = "https://example.org/a.slp"
    assert load_commands()["show"].arguments({"path_opt": link})[-1] == link
    assert load_commands()["doctor"].arguments({"output_file": "auto"})[-1] == "auto"


@pytest.mark.parametrize(
    ("name", "values", "secret"),
    [
        ("predict", {"headers": '{"Authorization": "Bearer abcdef123456"}'}, "abcdef123456"),
        ("download", {"headers": ["Authorization: Bearer abcdef123456"]}, "abcdef123456"),
        ("train", {"overrides": ["trainer_config.wandb.api_key=abcdef123456"]}, "abcdef123456"),
        ("show", {"path_opt": "https://me:abcdef123456@example.org/a.slp"}, "abcdef123456"),
        ("show", {"path_opt": "https://example.org/a.slp?sig=abcdef123456"}, "abcdef123456"),
    ],
)
def test_secrets_are_hidden(name: str, values: dict, secret: str) -> None:
    command = load_commands()[name]
    assert secret in " ".join(command.arguments(values))
    secrets = command.secrets(values)
    assert secret not in hide(" ".join(command.arguments(values)), secrets)
    assert secret not in hide(f"error near '{secret}'", secrets)


@pytest.mark.parametrize("link", ["http://@host/x.mp4", "http://:@host/x.mp4"])
def test_link_with_an_empty_login_hides_nothing_else(link: str) -> None:
    secrets = load_commands()["show"].secrets({"path_opt": link})
    assert "" not in secrets
    assert hide("sleap: predict", secrets) == "sleap: predict"


def test_password_is_hidden_as_typed_and_decoded() -> None:
    link = "https://me:p%40ss@example.org/a.slp"
    secrets = load_commands()["show"].secrets({"path_opt": link})
    assert hide("p%40ss and p@ss", secrets) == "*** and ***"
