# AutoSLEAP upgrade plan, version 5

> **Status: the mock-up (Step 1) was approved on 27.12.2026, with NiceGUI as the front-end. Step 2 (uv project) is done, and its tests pass on Windows, Linux and macOS 27. Step 3 (commands and job runner) is done. Step 4 is done: the model library, which keeps its own copy of each model, the converter, the batch and `autosleap run`. Step 5 is done: the window with its four pages. Step 6, the documentation, is in the [README](../README.md). What is left are the checks on the user's Mac and with a model of their own.** The approved design is in [design/](design/README.md). Test notes from before the approval: [PLAN_NOTES.md](PLAN_NOTES.md)

**Approving this accepts the keep, improve and drop list, which ends Step 0. I then make the mock-up (Step 1) and stop for your approval before writing any app code.**

Marks: [proof: …] means it was checked on 27.12.2026. {unverified} means it was not.

## What changed since version 4
- **New model library** that replaces the CSV, so top-down models work. It also loads each model once per batch.
- **Your full list is in:** the bugs, and what to keep, improve and drop.
- **The mock-up moves to Step 1.** You see the simplified app first, and the blocked PyTorch download doesn't hold it up.

## Context
AutoSLEAP runs SLEAP models over many videos. It is tied to SLEAP 1.3.3, conda, Python 3.7 and PySide2 [proof: README.md, environment.yml]. The version on GitHub can't finish a run from its own window [proof: test runs]. The goal is to improve it, not to replicate it.

**Your must-haves**
1. Latest SLEAP as the backend
2. uv instead of conda
3. A more modern front-end
4. Every command of sleap, sleap-io and sleap-nn
5. An empty model list to start, accepting old UNet models and the newer format
6. Conversion of old model files to the new format
7. Works on Windows and the latest macOS, on Apple Silicon

## Model library: a better way to cache models
The CSV has one path per row, and the app ignores its columns for the second top-down model, the options and the memory [proof: docs/sleap_model_paths.csv, classes.py]. The paths also point to a network server, so a moved folder breaks the entry.

**How it works**
1. You choose a model folder. For a top-down model you add both parts, and they become **one entry**.
2. AutoSLEAP reads the type and keypoints from the model's own files, so you type only a name. The sample models hold both [proof: training_config.yaml files].
3. It copies the weights and settings into its own library folder. Runs then work even if the original is moved or the server is offline. The original is never changed.
4. Each entry is one folder with the model files and a small `model.json`. There is no CSV and no database.

| Stored with each model | Why |
|---|---|
| Name, type and keypoints | For the tick-box list |
| One folder, or two for top-down | Both are always passed to SLEAP together |
| Your default options and notes | Replaces the ignored CSV columns |
| A fingerprint of the weights | Detects duplicates, and records which model made each result |
| Original location and date added | So you can trace it |

- **Checks when adding:** a top-down entry needs one centroid and one centered-instance model with the same keypoints. If a part is missing or doesn't match, the app says so and doesn't save it as ready.
- **Old UNet models** use the same library. A converted copy is stored beside the old one, linked to it.
- **Location:** your user folder by default. You can change it, for example to a shared lab folder.

**Loading once per batch**
- Today every video starts SLEAP again. A 20-frame test took 6.6 seconds, of which 0.6 seconds was prediction [proof: test run on CPU].
- The new app starts one process per model, loads the model once, and runs all the videos through it.
- I tested this with top-down, bottom-up and old UNet sample models, with and without tracking. Results were identical to loading the model fresh for each video [proof: 6 test runs, 2 videos, 20 frames each, CPU].
- Most of the time saved is SLEAP's start-up, so many short videos gain most and long videos gain little. Gains on a GPU are {unverified}.
- The process ends after each model, which frees the graphics card memory before the next one {unverified}.

## Bugs the new version must not repeat
Each one gets an automatic test. Bugs 1 to 6 were confirmed by running the code; 7 and 8 come from reading it.

| # | Bug today | In the new version |
|---|---|---|
| 1 | Run crashes at once in the window that `autosleap.py` opens (`gui18_possix.py`, line 586) | A test starts a real run from the front-end |
| 2 | Every run then fails unless a folder called `tracked` happens to exist where you start the app (`classes.py`, `read_config`) | Full paths everywhere, and folders are created when needed |
| 3 | Old results can pass as new when tracking fails on a repeat run | New files are written under a temporary name and replace old ones only after success |
| 4 | Failures look like success, listing "Created files" that don't exist | "Done" only if SLEAP succeeded and the files exist |
| 5 | Command-line mode ignores your video and uses the last saved one | What you type always wins over saved settings |
| 6 | `a.mp4` and `a.avi` give a single result, and browsing for a model replaces the video path | Separate results and separate fields |
| 7 | Run stays clickable during a run, and there is no cancel | Run is locked while running, and Cancel stops the current job |
| 8 | Top-down models can't run from the CSV, because only one model folder is passed on | The model library above |

## Keep
- One video or a whole folder, with one or more models
- Results in `tracked`, named `video.model.slp`, `.h5` and `.mp4`
- Last settings remembered, a log for each run, and a way to run without the window

## Improve
- One model list with tick boxes, replacing the CSV and manual modes and the menu of every combination
- A clear result for each video: done, failed with the reason, or cancelled
- Old results are never reused as new. If results already exist, the app asks whether to skip or replace them, and says if they came from a different model
- Two videos with the same name get separate results. The file type is added only when names clash, as in `a.avi.model.slp`
- Rendering at the video's own speed instead of always 50 frames per second
- All video types SLEAP reads, not only .mp4 and .avi
- Real fields for SLEAP options instead of free text

## Drop from the new app, keep in `legacy/`
- 35 of the 39 Python files, about 12,900 of 13,980 lines, which the app never uses [proof: line count and imports]
- The unused parallel and GPU memory code, the conda files and the startup text art
- The institute server paths, which won't be in the new code. They remain in `legacy/` and the public git history

## Repo and defaults
- **Repo:** https://github.com/WeissShahaf/autosleap/tree/update_dev, and the local copy on the Windows PC. I write only there, and only on `update_dev`.
- **Review:** each step is a group of commits. I report after each one, before starting the next, and end it with a [Ponytail](https://github.com/DietrichGebert/ponytail) review.
- **Front-end:** a browser-based app built with NiceGUI, reachable only from the computer it runs on.
- **Old files:** moved to `legacy/`, nothing deleted.
- **Jobs:** one at a time. I'd add parallel runs only if a test on the Windows PC shows they are faster.

## Old model conversion
| Model folder | What the app does |
|---|---|
| Newer format (`best.ckpt` and `training_config.yaml`) | Uses it directly |
| Old UNet (`best_model.h5` and `training_config.json`) | Uses it directly, and offers to convert it |
| Old, not UNet | Lists it as "needs retraining", says why, and won't run it |

- SLEAP has no convert command for models, so AutoSLEAP adds one using SLEAP's own reader [proof: sleap-nn `legacy_models.py`].
- All seven of SLEAP's old sample models converted. I compared six before and after, and the predicted points were identical [proof: test runs].
- It stops with an error if any weight doesn't fit. You can compare both versions on a video.
- Converted models are for predicting or starting new training, not for continuing an old training run.

## Command coverage
There are 27 commands with about 460 arguments and options [proof: read from the installed packages].

| Source | Commands |
|---|---|
| `sleap` (22) | label, doctor, system, train, predict, track, eval, export-model, show, filenames, convert, export, split, unsplit, merge, trim, fix, embed, unembed, reencode, transform, render |
| only in `sio` (2) | apply-crops, download |
| only in `sleap-nn` (3) | config, eval-tracking, info |

One piece of code builds every form from the installed SLEAP packages. A test fails if any command or option has no field. `label` opens SLEAP's own window, `config` runs in automatic mode or opens in a terminal, and `train` gets a settings file picker, an editor and a box for overrides.

## Windows and macOS
- The latest macOS is 27.3.1 and runs only on Apple Silicon [proof: MacRumors]. Intel Macs are not covered.
- SLEAP 1.6.6, PyTorch 2.16 and NiceGUI 4.2 can be installed together for both systems [proof: uv resolution; not yet run on either].
- On a Mac, TensorRT export isn't available and half precision has no effect [proof: SLEAP docs]. The app greys these out and says why.
- Linux stays supported. Without a screen it needs `libegl1` [proof: test run].

## Steps
**0. Ponytail simplification.** Audit done. Approving this plan approves the list.

**1. Mock-up, for your approval.** A clickable Claude Design mock-up in light and dark mode, saved in `docs/design/` once approved:
- **Batch:** choose videos, tick models, run, and see the result for each video
- **Models:** empty library, adding a top-down pair, converting, and "needs retraining"
- **Tools:** all 27 commands, searchable, with `trim` and `predict` worked out in full
- **Jobs:** waiting, running, finished, failed and cancelled

GPU and version details sit in the page header. It uses only real command names, SLEAP's sample models, your repo's example video, results from real runs, or empty screens.

**2. uv project.** `pyproject.toml`, `uv.lock` and `src/autosleap/` on Python 3.13, with sleap 1.6.6, sleap-io 0.9.6 and sleap-nn 0.3.5 pinned. Install choices: CPU, three CUDA versions, and Apple Silicon. Old files move to `legacy/`. Automatic tests on Windows, Linux and macOS 27.

**3. Commands and job runner.** Reads the SLEAP commands, builds safe calls, and runs them with progress, logs and cancel. Fixes bugs 2, 4 and 7.

**4. Model library and batch.** The library, converter and one-load-per-batch process, using SLEAP's own `sleap_nn.load_models`. A batch is predict, export and render for each video and model. `autosleap run` does the same without the front-end. Fixes bugs 3, 5, 6 and 8.

**5. Front-end.** The four pages in NiceGUI, matching the approved mock-up. Anything that can overwrite or delete a file asks first. Fixes bug 1, and the window's side of 6 and 7.

Decided on 30.12.2026:
- `label` opens outside the job queue, so it doesn't hold up a batch, and it stays open when AutoSLEAP quits.
- A command from Tools without an output asks for a folder each time.
- There is no command for adding models, because the Models page does it.

**6. Documentation.** A short README with install steps for Windows and Mac, and screenshots from your real data. (01.01.2027: the screenshots show SLEAP's sample videos and models, because the repo is public and there is no model of the user's own yet.)

## Checks before it counts as done
- **Automatic, on all three systems:** the eight bug tests, command coverage, conversion of SLEAP's sample models, and a short prediction.
- **Model library:** a top-down pair is added once and runs. A wrong pair is refused. A run still works after the original folder is moved.
- **One load per batch:** results match SLEAP's own `predict` command with the same options.
- **Your list:** every "keep" and "improve" item is shown working, and every "drop" item is gone.
- **On the Windows PC:** clean install, then a GPU batch with your repo's example video, including speed and memory.
- **On your Apple Silicon Mac:** clean install, a prediction on the Apple GPU, and opening SLEAP's labelling window.
- **With your own model:** a full run using the first model you add or train. Until then, accuracy on your data stays {unverified}.
- Cancel works, and one bad video doesn't stop the rest.

## Risks
- Copying models uses disk space. The library shows each model's size.
- If you retrain a model in its original folder, the library keeps the version you added. You add the new one as a new entry, so old results stay traceable.
- Old models with unusual UNet settings may not convert. The converter then says which weights didn't fit.
- NiceGUI may not match every detail of the mock-up {unverified}. I'll show you any difference.
- SLEAP updates often [proof: PyPI]. Versions stay pinned, and each upgrade goes through the tests.

## What I need from you
- **Now:** only your approval of this plan.
- **For Step 2:** `download.pytorch.org` allowed in the cloud network settings, or your OK to create the lock file on the Windows PC.
- **Later:** your approval of the mock-up, your Mac for the final check, and one model of yours, old or new.

Not included: a packaged .exe or Mac app, access for several users, and features beyond SLEAP's own.
