# AutoSLEAP

Run [SLEAP](https://sleap.ai) pose-tracking models over many videos.

**AutoSLEAP is being rebuilt on this branch, and there is no new app to open yet.** What works today is the installation, which gives you the current SLEAP command line tools. The [plan](docs/PLAN.md) lists the steps, and the [approved design](docs/design/README.md) shows how the app will look. The old app is in [legacy/](legacy/README.md).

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

## Run the tests

```
uv run --no-sync pytest
```

The first run downloads SLEAP's sample models from PyPI (28 MB).

## License

MIT, see [LICENSE](LICENSE).
