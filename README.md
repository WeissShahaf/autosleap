# AutoSLEAP

Run [SLEAP](https://sleap.ai) pose-tracking models over many videos.

**AutoSLEAP is being rebuilt on this branch, and there is no window to open yet.** What works today is the installation, which gives you the current SLEAP command line tools, and running a batch from the command line. The [plan](docs/PLAN.md) lists the steps, and the [approved design](docs/design/README.md) shows how the app will look. The old app is in [legacy/](legacy/README.md).

## Install

You need [uv](https://docs.astral.sh/uv/getting-started/installation/) and git. uv installs Python 3.13 for you.

```
git clone --branch update_dev https://github.com/WeissShahaf/autosleap
cd autosleap
```

Then run the line for your computer:

| Computer | Command |
|---|---|
| Mac with Apple Silicon | `uv sync` |
| Windows or Linux with an NVIDIA GPU | `uv sync --extra cuda130` |
| Windows or Linux without a GPU | `uv sync --extra cpu` |

For older NVIDIA drivers, use `cuda128` or `cuda118` instead of `cuda130`. Linux without a screen also needs `sudo apt-get install libegl1`.

Use the same `--extra` in later `uv sync` and `uv run` commands, or uv switches PyTorch back.

## Check the installation

```
uv run --no-sync sleap doctor
```

## Run a batch

AutoSLEAP keeps its own copy of your models. Until the window is there, add a model with Python. A top-down model is two folders, one centroid and one centered-instance model:

```
uv run --no-sync python
>>> from pathlib import Path
>>> from autosleap.library import Library
>>> Library().add([Path("path/to/centroid"), Path("path/to/centered_instance")], "fly")
```

Only add models from people you trust, because a model file can contain code that runs when SLEAP opens it.

Then run videos, or whole folders of them, with one or more models:

```
uv run --no-sync autosleap run path/to/videos -m fly -- --tracking
```

- Each video gets `video.model.slp`, `.h5` and `.mp4` in a folder called `tracked` beside it.
- Options for SLEAP go after the two dashes. `uv run --no-sync sleap predict --help` lists them.
- What you leave out is taken from your last run.
- If results exist already, add `--skip` to keep them or `--replace` to make new ones. Old results stay until the new ones are complete.
- The exit code is 0 if everything worked, 1 if a video failed, and 2 if there is something to correct first.

## Run the tests

```
uv run --no-sync pytest
```

The first run downloads SLEAP's sample models from PyPI (28 MB).

## License

MIT, see [LICENSE](LICENSE).
