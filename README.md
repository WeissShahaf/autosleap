# AutoSLEAP

Run [SLEAP](https://sleap.ai) pose-tracking models over many videos.

You choose videos and models in a window in your browser, press Start, and get the results for each video. The same runs work from the command line. This page shows how to set it up and use it.

![The Batch page after four runs: two videos with two models, and a frame with the predicted poses](docs/images/batch.webp)

- [Set up](#set-up)
- [Quick start](#quick-start)
- [The window](#the-window): [Batch](#batch), [Models](#models-in-the-window), [Tools](#tools), [Jobs](#jobs)
- [Results](#results)
- [Command line](#command-line): [models](#models), [old models](#old-models), [run videos](#run-videos), [other SLEAP commands](#other-sleap-commands)
- [If something goes wrong](#if-something-goes-wrong)
- [About this project](#about-this-project)

## Set up

You do this once. Type the commands in **PowerShell** on Windows, or in **Terminal** on Mac and Linux. Press Enter after each line.

### 1. What you need

- A computer with Windows, Linux (x86_64) or a Mac with Apple Silicon. An NVIDIA graphics card (GPU) or an Apple Silicon Mac makes it much faster.
- About 5 GB of free disk space on Windows with an NVIDIA GPU. The download cache of uv needs more on top.
- [git](https://git-scm.com/downloads), which downloads the code.
- [uv](https://docs.astral.sh/uv/getting-started/installation/), which installs Python 3.13, SLEAP and everything else. You don't need conda.

To install uv on Windows:

```
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

To install uv on Mac or Linux:

```
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Then close the window and open a new one, so that it finds uv.

### 2. Get the code

```
git clone --branch update_dev https://github.com/WeissShahaf/autosleap
cd autosleap
```

This makes a folder called `autosleap` and goes into it. Run all commands on this page from that folder. When you open a new window later, go there first with `cd`.

### 3. Install

Run the **one** line that fits your computer:

| Computer | Command |
|---|---|
| Mac with Apple Silicon | `uv sync` |
| NVIDIA GPU, driver 580 or newer | `uv sync --extra cuda130` |
| NVIDIA GPU, driver 525 to 579 | `uv sync --extra cuda128` |
| NVIDIA GPU, driver 450 to 524 | `uv sync --extra cuda118` |
| Windows or Linux without an NVIDIA GPU | `uv sync --extra cpu` |

To see your driver version, run `nvidia-smi` and look for `Driver Version` or `KMD Version` at the top. The numbers are [NVIDIA's minimum versions](https://docs.nvidia.com/deploy/cuda-compatibility/minor-version-compatibility.html). If you can, update the driver and use `cuda130`, the only GPU choice that has been tried so far.

Linux without a screen also needs this:

```
sudo apt-get install libegl1
```

### 4. Check the installation

```
uv run --no-sync sleap doctor
```

With an NVIDIA GPU, the part `[GPU / CUDA]` should name your card, and the `PyTorch` line should say `CUDA`:

```
[GPU / CUDA]
  NVIDIA Driver: 621.47
  GPU 0:         NVIDIA RTX 4500 Ada Generation (20155 MB free / 23034 MB)
  PyTorch:       v2.14.1+cu130 (CUDA 13.0)
```

If it doesn't, see [If something goes wrong](#if-something-goes-wrong).

### Update later

Get the newest code, then run the **same** install line as before. For example:

```
git pull
uv sync --extra cuda130
```

- **Always use the same `--extra`.** Without it, uv replaces PyTorch with another version, and on Windows that one can't use the GPU.
- **Keep `--no-sync` in the commands on this page.** Without it, `uv run` changes the installation in the same way.

## Quick start

You need a trained SLEAP model and a video.

**1. Open AutoSLEAP:**

```
uv run --no-sync autosleap
```

It opens in your browser. Everything stays on your computer.

**2. Add your model.** Go to **Models** and press **Add a model**. Press **Choose a folder** and pick the folder of your model. For a top-down model, do this twice, once for each of its two folders. Type a name, such as `fly`, and press **Save model**.

**3. Run a video.** Go to **Batch** and press **Add videos**. Tick your model, and press **Start 1 run**.

**4. Look at the results.** They are in a new folder called `tracked`, beside your video: `video.fly.slp`, `video.fly.h5` and `video.fly.mp4`, if your model is called `fly`.

## The window

The pictures show SLEAP's own sample videos and models.

### Batch

Run your models on many videos, and see what became of each one. The picture at the top of this page shows it.

1. Press **Add videos**, or **Add a folder** for all videos directly inside it.
2. Tick the videos and the models. Every ticked model runs on every ticked video, and each circle is one run.
3. Change the options if you need to. A field that you leave empty uses the value in grey, or the one you saved with the model. To test on a few frames first, type for example `0-199` under **Frames**.
4. Press **Start**. Press a circle to see its picture, its files and its log.

**Cancel** stops the whole batch. Runs that are done keep their results.

### Models in the window

Add, convert, compare and remove models. AutoSLEAP keeps its own copy of each one, and your original files are never changed.

![The form for a new top-down model, with both folders found](docs/images/add-model.webp)

- **Only add models from people you trust.** A model file can contain code that runs when SLEAP opens it.
- **Notes and default options** are saved with the model. The options are used in every run with it, unless Batch says otherwise.
- **An old UNet model** runs as it is. To get a copy in the current format, press **Convert to the new format**. You can then compare the two on one of your videos.
- **Remove this model** deletes AutoSLEAP's copy, not your original folder.

![The list of models, with an old one that can be converted](docs/images/models.webp)

### Tools

Every command of SLEAP, with all its options, such as `trim`, `render` and `train`. Choose a command, fill in the form and press **Run**. The exact command is shown above the button.

![The Tools page with the command trim](docs/images/tools.webp)

- **It asks for a folder** if you don't say where the result should go.
- **`label` opens SLEAP's own window.** It doesn't wait for other jobs, and it stays open when you quit AutoSLEAP.
- **`config` runs in automatic mode,** or asks its questions in a terminal.
- **`export-model` makes an ONNX file** for use in other programs. Its points are rounded, by up to about 2 pixels in our test with a sample model, so use the normal model for analysis. Convert an old model on the page Models first.
- **Passwords and access keys** that you type here are hidden in the log, and are forgotten when you quit.

### Jobs

What is running, waiting and done since you opened AutoSLEAP, with the log of each job.

![The Jobs page with five finished jobs and a log](docs/images/jobs.webp)

### Good to know

- **Closing the browser tab stops nothing.** Run `uv run --no-sync autosleap` again to get the page back. A second window doesn't start a second AutoSLEAP.
- **To quit,** press Ctrl+C in the window where you started AutoSLEAP. This also stops what is running. Finished results stay.
- **One job runs at a time.** The others wait. If one fails, the rest carry on. Adding and converting models doesn't wait.
- **If the window for choosing files doesn't open,** press **Paste a path** and type or paste it.
- **Nothing is replaced without asking.** If results exist, you choose to keep or replace them.
- **Your last videos, models and options are remembered.** `autosleap run` uses the same ones.

## Results

| File | What it is for |
|---|---|
| `video.model.slp` | The predictions. Open it in SLEAP to look at them or correct them |
| `video.model.h5` | The points as numbers, for analysis in Python, MATLAB or other programs |
| `video.model.mp4` | The video with the points drawn on it, at the original speed |

If a folder has two videos that differ only in type, such as `a.mp4` and `a.avi`, the type is part of the name: `a.avi.model.slp`.

The logs are in the folder `logs`, beside the `models` folder from the table under [Models](#models).

## Command line

You can do the same without the window, for example in a script. Put paths that contain spaces in quotes.

### Models

AutoSLEAP keeps its own copy of each model in a library. Your original files are never changed, and you can move them afterwards.

> **Only add models from people you trust.** A model file can contain code that runs when SLEAP opens it.

**What a model folder must contain**

| Model | Files |
|---|---|
| Trained with a current SLEAP | `training_config.yaml` and `best.ckpt` |
| Trained with an old SLEAP, UNet | `training_config.json` and `best_model.h5` |

All Python lines below go into the Python that you start with `uv run --no-sync python`. Type `exit()` to leave it. Start with these two lines each time:

```python
from pathlib import Path
from autosleap.library import Library
```

**Add a model that is one folder** (single-instance, bottom-up or multi-class bottom-up):

```python
Library().add([Path(r"path/to/model_folder")], "fly")
```

**Add a top-down model.** It is two folders: one centroid model, and one centered-instance or multi-class top-down model. Both must have the same keypoints. The order doesn't matter.

```python
Library().add([Path(r"path/to/centroid"), Path(r"path/to/centered_instance")], "mouse")
```

**See your models:**

```python
print(*[(m.name, m.type, m.keypoints, m.problem or "ready") for m in Library().models()], sep="\n")
```

**Names** become part of the result files. They can have up to 80 characters, but not `< > : " / \ | ? *`, no dot at the start or end, and no names that Windows reserves, such as `con`. Capital letters don't make a name different.

If you train a model again, add it under a new name. The library keeps the version you added before.

**Where the library is**

| System | Folder |
|---|---|
| Windows | `%LOCALAPPDATA%\AutoSLEAP\models` |
| Mac | `~/Library/Application Support/AutoSLEAP/models` |
| Linux | `~/.local/share/autosleap/models` |

To use another place, such as a shared lab folder, write `Library(Path(r"path/to/library"))` instead of `Library()`, and add `--library "path/to/library"` when you run videos.

### Old models

**Old UNet models work as they are.** Add them in the same way. You can also convert one to the current format, for example to start a new training from it:

```python
from autosleap.convert import convert

convert(Library(), "old_fly", "new_fly")
```

This adds `new_fly` to the library and keeps `old_fly`.

- Points can differ slightly from SLEAP 1.3.3, converted or not. Old bottom-up and centroid models can contain an extra step that refines the points, and the current SLEAP doesn't use it.
- If the weights don't fit, AutoSLEAP refuses the model and says which ones.
- **Old models that aren't UNet can't run.** They are listed with "Needs retraining".

### Run videos

**One video, or several:**

```
uv run --no-sync autosleap run "path/to/one.mp4" "path/to/two.avi" -m fly
```

**All videos in a folder.** AutoSLEAP takes the mp4, avi, mov, mj2, mkv and seq files directly inside it, not those in folders below it. Other video types that SLEAP reads, such as tif, must be named one by one.

```
uv run --no-sync autosleap run "path/to/videos" -m fly
```

**Several models.** Each one runs on every video:

```
uv run --no-sync autosleap run "path/to/videos" -m fly -m mouse
```

**With SLEAP options.** They go at the end, after two dashes. This one also tracks each animal from frame to frame:

```
uv run --no-sync autosleap run "path/to/videos" -m fly -- --tracking
```

To see all options, run `uv run --no-sync sleap predict --help`. AutoSLEAP sets the video, model and output options itself.

**Good to know**

- **Your last run is remembered.** What you leave out is taken from it: videos, models, library folder and SLEAP options. What you type always wins. To run without the SLEAP options of last time, end the command with `--` and nothing after it.
- **Existing results are never replaced without asking.** The run stops and tells you. Then add `--skip` to keep them, or `--replace` to make new ones. Put this before the two dashes. Old results stay until the new ones are complete.
- **One bad video doesn't stop the others.** You see `finished`, `skipped` or `failed` with the reason for each video.
- **To stop,** press Ctrl+C. Results that are finished stay.
- **For scripts:** the exit code is 0 if everything worked, 1 if a video failed, 2 if there is something to correct first, and 130 if you stopped it.

### Other SLEAP commands

The page Tools has all of these. To type them instead, put `uv run --no-sync` before each one:

| Command | What it does |
|---|---|
| `uv run --no-sync sleap label` | Opens SLEAP's own window, for labelling and training |
| `uv run --no-sync sleap --help` | Lists the commands of SLEAP, such as `train`, `predict` and `render` |
| `uv run --no-sync sio --help` | Lists tools for label and video files |
| `uv run --no-sync sleap-nn --help` | Lists tools for training and evaluating models |

## If something goes wrong

| What you see | What to do |
|---|---|
| `uv` is not found | Close the window and open a new one |
| `Open AutoSLEAP with the autosleap command, not with this address.` | Run `uv run --no-sync autosleap` again and use the page that it opens |
| `sleap doctor` doesn't show CUDA in the `PyTorch` line | Run your install line from [step 3](#3-install) again, with the `--extra` |
| `Add --skip to keep these results, or --replace to make new ones` | Results exist already. Add one of the two |
| `This is a centered_instance model. Add its centroid model too.` | A top-down model needs both folders, see [Models](#models) |
| `This is a centroid model. Add its centered-instance model too.` | The same |
| `There is no model called ...` | Check the name with the line under "See your models". Capital letters matter here |
| `... is not a SLEAP model: it has no training_config file` | Choose the folder that contains the files listed under [Models](#models) |
| `Could not read ... it reports no frames` | The video is damaged or not complete. Copy it again |
| `Module onnx is not installed!` | Run your install line from [step 3](#3-install) again |
| `Choose at least one video and one model` | On the first run, give both |

If the reason isn't clear, open the log that AutoSLEAP names at the end.

## About this project

**Tested on:** the automatic tests pass on Windows, Linux and macOS 27 on Apple Silicon. The window has also been tried by hand on Windows and Linux, not yet on a Mac. Of the graphics cards, only an NVIDIA GPU on Windows has been tried, not yet the GPU of a Mac.

- [Plan](docs/PLAN.md): what is done and what comes next
- [Approved design](docs/design/README.md): how the app looks
- [Old app](legacy/README.md): the version for SLEAP 1.3.3

To run the tests (the first time downloads 28 MB of SLEAP's sample models and videos):

```
uv run --no-sync pytest
```

MIT license, see [LICENSE](LICENSE).
