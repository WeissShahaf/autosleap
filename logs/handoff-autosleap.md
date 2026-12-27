# active-memory handoff: AutoSLEAP upgrade

**Handoff #2** · 2026-12-27 · Lineage: #1 (2026-12-27): plan versions 1 to 5, Step 0 audit, clickable mock-up made and waiting for approval; #2 (2026-12-27): mock-up approved with NiceGUI, design saved, old app moved to `legacy/`, uv project files drafted but not committed

## 0. Instructions for Claude (read first)

You are continuing work from a previous chat. That chat is gone; this file is the complete context and the source of truth.

1. Read this whole file before replying.
2. Follow sections 3 (Style), 4 (Hard rules) and 5 (Corrections) in every reply, for the rest of this chat. They override your defaults.
3. Use the values in section 8 exactly. Never round, re-estimate, or "correct" them.
4. Do not suggest anything listed in section 7 (Changed / rejected) again unless the user brings it up.
5. Code word: None active. If the user types /amcodeword, start every reply with the phrase they choose (default "Yes Boss!").
6. Your first reply: at most 5 lines covering the goal, the current state, and the next step (section 11). Mention any files from section 13 that were not attached. Ask the questions in section 12 if there are any. End with "Ready to continue with <next step>?" Then wait for the user's go.

## 1. Mission
- **Goal:** rebuild AutoSLEAP, an app that runs SLEAP pose-tracking models over many videos, on the latest SLEAP. The user's words: "The goal is not to replicate but to improve".
- **Done looks like:** all seven must-haves work, and every check in the section "Checks before it counts as done" of `docs/PLAN.md` passes, including tests on the user's Windows GPU PC and Apple Silicon Mac.
- **Must-haves:**
  1. Latest SLEAP as the backend
  2. uv instead of conda
  3. A more modern front-end
  4. Every CLI feature of sleap, sleap-io and sleap-nn
  5. Empty model list to start; old UNet models and the newer format both load
  6. Conversion of old model files to the new format
  7. Windows and the latest macOS, on Apple Silicon
- **Why it matters / context:** the old app is tied to SLEAP 1.3.3, conda, Python 3.7 and PySide2, and the version on GitHub cannot finish a run from its own window.

## 2. About the user (as relevant to this work)
- Owns the public repo `WeissShahaf/autosleap`. Use they/them.
- Tests on a Windows PC with a GPU and an Apple Silicon Mac. Replies should also read well on a phone.
- Also maintains EasySort, a NiceGUI app in a separate repo.

## 3. Style & communication
- **Language:** English.
- **Tone:** plain, direct, complete sentences. No filler.
- **Reply length:** short; answer or decision first. Details only when needed.
- **Formatting:** light bullets or a small table. No em-dashes or arrows. Dates as DD.MM.YYYY.
- **Evidence tags:** every claim gets `[proof: …]` if it was checked in the session, or `{unverified}` if not. Put a space or punctuation straight after the closing `]`.
- **Working style:** plan first, ask clarifying questions, review the plan before sending it, one step at a time, report after each step. Send commits for review step by step.
- **Avoid:** made-up data, long replies, asking the same thing twice, technical names of the chat system.

## 4. Hard rules (word for word)
1. "you can only write to the local repo folder or github repo on the updates dev branch for the autosleap job" (the branch is `update_dev`; no other branch, never `main`)
2. "Easysort is a read only folder for you"
3. "never make up data, or use synthetic data. always use the user's data unless specifically asked by the user."
4. "when planning, ask clarifying questions, and review your plan before finalizing your response."
5. "launch local sessions with a --model opusplan flag."
6. "The goal is not to replicate but to improve"
7. "start with a clean slate on models. allow Unet and newer format"
8. "this means plan must include conversion of old to new sleap model files"
9. "also must work on windows and latest macOS" and "Apple Silicon"
10. Never delete files; give the path and the command instead (standing rule from the project notes, not a quote).
11. The mock-up must be approved before any front-end code is written (from the approved plan). Approved on 27.12.2026.
12. The repo is public: keep PC names, folder paths, email addresses and secrets out of it (a precaution Claude took and told the user about, not a quote).
13. Handoffs: "save handoff locally in repo. reply with prompt to your next session including role, full path to the handoff file, comms protocols, and open tasks and questions"

## 5. Corrections log
| # | Claude did | The user wanted |
|---|---|---|
| 1 | Sent plan version 1 for approval while the repo was not available | "Kepp as plan only. Wait for the repo" |
| 2 | Left the mock-up and repo details out of the plan | "Add mock up to plan. And repo details" |
| 3 | Planned to rebuild the app's features as they were | "Add to the plan a pre stage of ponytail simplification of the app. The goal is not to replicate but to improve" |
| 4 | Listed bug 8 (top-down models can't run from the CSV) without a better design | "think of a better way to cache models" |
| 5 | Sent the bug, keep, improve and drop list only as a message | Add it to the plan, and save the plan and the notes as .md files in the repo |

## 6. Decisions
| Decision | Why |
|---|---|
| Plan version 4 approved on its card | User's call; replaced by version 5 |
| Mock-up approved, NiceGUI as the front-end | The user chose "Approve, start the uv project" on 27.12.2026 at 22:03 UTC. The option's text: "I save the design in docs/design/ and start Step 2 on update_dev, with NiceGUI as the planned front-end." |
| A fresh thread takes over from this file | "thread to take over from the handoff? yes" (27.12.2026, 22:07 UTC) |
| Mock-up comes before the uv project | "let's start with the mockup as suggested" |
| Plan and notes live in `docs/PLAN.md` and `docs/PLAN_NOTES.md` | "save plan as .md file in repo" and "save your notes too" |
| Empty model list; the four old models are not carried over | "start with a clean slate on models" |
| macOS means Apple Silicon only | "Apple Silicon" |
| "Ponytail" means https://github.com/DietrichGebert/ponytail, rules followed but not installed | Claude's reading, stated in the approved plan |

**Claude's proposals, not confirmed by the user:** the model library that keeps its own copy of each model, one model load per batch, one job at a time, Python 3.13.

## 7. Changed / rejected
- CSV list of models → model library with one entry per model, holding both folders of a top-down model
- Menu with every model combination → tick boxes
- uv project as Step 1 → mock-up as Step 1, uv project as Step 2
- Five pages with a System page → four pages (Batch, Models, Tools, Jobs), with GPU and version in the header
- One branch and pull request per step → groups of commits on `update_dev`
- Plan versions 1 to 4 → version 5
- The version 5 plan card was declined without a comment. The user later wrote "let's start with the mockup as suggested". So the mock-up is approved to make, but version 5 as a whole was never explicitly approved.
- The first keep, improve and drop card was skipped, so it carries no approval.

## 8. Data & facts (exact)
**Versions** (PyPI, 27.12.2026)

| Package | Version |
|---|---|
| sleap | 1.6.6 |
| sleap-io | 0.9.6 |
| sleap-nn | 0.3.5 |
| nicegui | 4.2.0 |
| PySide6 | 6.12.1 (SLEAP already installs it) |
| torch | 2.16.0 |
| Python planned | 3.13 (SLEAP needs below 3.14) |
| macOS latest | 27.3.1, Apple Silicon only |

**Repo**
- https://github.com/WeissShahaf/autosleap, branch `update_dev`. Starting commit `6fe5ec0`, the same on `main`. Plan commit `87a5624`. Design commit `a287f1a`. Commit that moved the old app `4331ffc`.
- The old app is in `legacy/`: 39 Python files, 13,980 lines. It uses 4 of them, 1,048 lines: `sleapgui/autosleap.py`, `gui18_possix.py`, `classes.py`, `utils.py`.
- No automated tests are committed, and there is no `CLAUDE.md`.

**Commands**
- 27 commands, about 460 arguments and options. The mock-up has 447 fields, because an input that can be given in two ways gets one field. `predict` has 118 and `trim` has 9 (8 fields).
- `sleap predict … --gui` prints one JSON line per step (`n_processed`, `n_total`, `rate`, `eta`) and errors as JSON (`error`, `type`, `message`). Use it for progress.
- `sleap predict --tracking.tracker` is rejected.

**Test results** (cloud machine, CPU only)
- One 20-frame prediction through the command line: 6.6 seconds, of which 0.6 was prediction.
- `sleap_nn.load_models(paths, …)` returns an object that can be reused. Reuse gave identical results in 6 runs: top-down, bottom-up and old UNet, each with and without tracking, 2 videos, 20 frames.
- Converter: 7 of 7 SLEAP sample models converted; 6 compared on 20 frames, largest difference 0 pixels; `centered_instance_with_scaling` converted but not compared.
- uv resolution passes for Linux, Windows and Apple Silicon on Python 3.12 and 3.13. Nothing has been run on Windows, a Mac or a GPU.

| Full run, 1100 frames | Detections | Frames per second |
|---|---|---|
| centered_pair_small, top-down | 2322 | 18.6 |
| centered_pair_low_quality, top-down | 2332 | 18.8 |
| centered_pair_small, bottom-up | 357 | 14.7 |
| centered_pair_low_quality, bottom-up | 351 | 15.1 |

**Bugs in the old app that must not return:** the eight in `docs/PLAN.md`. Bugs 1 to 6 were confirmed by running the code with a PySide6 stand-in for PySide2, 7 and 8 by reading it.

**Setup traps**
- `download.pytorch.org` is blocked in the cloud environment (403). The CUDA lock file needs it. Torch from PyPI works for CPU tests.
- Headless Linux needs `libegl1`, or SLEAP prediction fails on import.
- PyTorch stopped building for CUDA 12.8 with release 2.12, so the `cuda128` choice will get an older PyTorch. Which versions the three CUDA choices get is unknown until the lock file is made. PyPI's Linux build of torch 2.16.0 is `+cu132`.
- SLEAP's own `pyproject.toml` offers CUDA 11.8, 12.8 and 13.0, which the draft follows.
- GitHub blocks reading the repo's Actions settings from the cloud, so it is unknown whether Actions are switched on.
- Runner label `xcode-27` gives macOS 27 on GitHub. SLEAP's own tests turn the Apple GPU off on hosted Macs.
- NiceGUI listens on `0.0.0.0` by default outside native mode. Set the host to `127.0.0.1`.
- Old model settings can state the wrong number of colour channels. Read it from the `.h5` weights.

## 9. People, terms & names
- **People:** the user: repo owner and only decision maker.
- **Terms & nicknames:** Ponytail = a rule set for writing only the code a task needs; top-down model = two folders, one centroid and one centered-instance; "cache models" = how the app stores and reuses models.
- **Names in use:** results are `video.model.slp`, `.h5` and `.mp4` in a `tracked` folder beside the video; pages are Batch, Models, Tools and Jobs; planned command is `autosleap run`; package folder `src/autosleap/`.

## 10. Work state
| Item | Status | Version / location | Notes |
|---|---|---|---|
| Plan | Version 5, in use | `docs/PLAN.md` | Status line updated. The card for the whole plan was declined, and steps are approved one at a time |
| Plan notes | Saved | `docs/PLAN_NOTES.md` | Written before the mock-up was approved |
| Step 0, audit | Done | `docs/PLAN.md` | |
| Step 1, mock-up | Approved 27.12.2026 | `docs/design/`, commit `a287f1a`; https://claude.ai/artifact/MKhrx1XFdb1BXsFkD5zCdz | Saved files match the approved version |
| Step 2, old app to `legacy/` | Done | commit `4331ffc` | Nothing deleted. The old README stays at the top level with a note, until the new one is written |
| Step 2, project files | Drafted, not committed | "Drafts for Step 2" below | Nothing was committed because there is no lock file yet, and the tests on GitHub need it |
| Step 2, `uv.lock` | Not started | | Needs `download.pytorch.org` |
| Step 2, tests on Windows, Linux and macOS 27 | Not started | | Never run on GitHub |
| Step 2, new README and Ponytail review | Not started | | |
| Steps 3 to 6 | Not started | `docs/PLAN.md` | Commands and jobs; models and batch; front-end; documentation |

**Mock-up details**
- "Start here" is the whole clickable app. The other seven frames are fixed views of it: Batch finished, Models empty, Models, Tools trim, Tools predict, Jobs, Batch in dark mode.
- All results replay real runs on SLEAP's sample videos. `truncated.mp4` is a sample cut short to get a real error. The entry in brackets is a placeholder for an old model that isn't UNet.
- These don't do anything yet: Add videos, Add a folder, Run in Tools, and the Batch option fields.
- Checked in light and dark mode at desktop size, not on a phone.

**Trial converter** (worked on all seven samples; a starting point for Step 4, not finished code)

```python
# usage: python convert.py OLD_MODEL_FOLDER NEW_FOLDER   (sleap-nn 0.3.5)
import sys, torch, lightning
from pathlib import Path
from omegaconf import OmegaConf
from sleap_nn.inference import loaders as L
from sleap_nn.training import lightning_modules as M
from sleap_nn.legacy_models import get_keras_first_layer_channels

src, dst = Path(sys.argv[1]), Path(sys.argv[2])
dst.mkdir(parents=True, exist_ok=True)
cfg, _ = L._load_training_config(str(src))
mt = next(k for k, v in cfg.model_config.head_configs.items() if v is not None)
cls = {
    "single_instance": M.SingleInstanceLightningModule,
    "centroid": M.CentroidLightningModule,
    "centered_instance": M.TopDownCenteredInstanceLightningModule,
    "bottomup": M.BottomUpLightningModule,
    "multi_class_bottomup": M.BottomUpMultiClassLightningModule,
    "multi_class_topdown": M.TopDownCenteredInstanceMultiClassLightningModule,
}[mt]
mod, cfg, _ = L._load_lightning_module(cls, str(src), model_type=mt, device="cpu")
torch.save(
    {"state_dict": mod.state_dict(), "pytorch-lightning_version": lightning.__version__,
     "epoch": 0, "global_step": 0},
    dst / "best.ckpt",
)
cfg.model_config.backbone_config.unet.in_channels = get_keras_first_layer_channels(
    str(src / "best_model.h5")
)
OmegaConf.save(cfg, dst / "training_config.yaml")
```

**Drafts for Step 2** (not committed)

What was checked: the four tests passed on Linux with Python 3.13 and torch from PyPI, installed with `uv pip`, and `ruff` passed. What was not checked: `uv lock`, `uv sync`, the CPU and CUDA choices, the package build, and the GitHub workflow.

Also needed:
- `src/autosleap/__init__.py`, holding only `"""Run SLEAP models over many videos."""`
- `.python-version`, holding `3.13`
- `.gitignore`, with `.venv/`, `__pycache__/`, `*.pyc`, `.pytest_cache/`, `.ruff_cache/` and `dist/`
- `tests/data/`, copied from https://github.com/talmolab/sleap: `tests/data/videos/small_robot_3_frame.mp4`, the files `best_model.h5` and `training_config.json` from `tests/data/models/minimal_robot.UNet.single_instance/` (kept in a folder of that name), and its `LICENSE` saved as `SLEAP_LICENSE`

On a Mac, a plain `uv sync` should give the Apple GPU build of PyTorch from PyPI, so there is no Mac extra. That is not tested.

`pyproject.toml`

```toml
[project]
name = "autosleap"
version = "1.0.0.dev0"
description = "Run SLEAP models over many videos"
readme = "README.md"
license = "MIT"
license-files = ["LICENSE"]
requires-python = "==3.13.*"
dependencies = [
    "sleap==1.6.6",
    "sleap-io==0.9.6",
    "sleap-nn==0.3.5",
]

# Without an extra, PyTorch comes from PyPI: the Apple GPU build on a Mac, CPU only on Windows.
[project.optional-dependencies]
cpu = ["torch", "torchvision"]
cuda118 = ["torch; sys_platform != 'darwin'", "torchvision; sys_platform != 'darwin'"]
cuda128 = ["torch; sys_platform != 'darwin'", "torchvision; sys_platform != 'darwin'"]
cuda130 = ["torch; sys_platform != 'darwin'", "torchvision; sys_platform != 'darwin'"]

[dependency-groups]
dev = ["pytest", "ruff"]

[build-system]
requires = ["uv_build>=0.11.32,<0.15"]
build-backend = "uv_build"

[tool.uv]
environments = [
    "sys_platform == 'win32' and platform_machine == 'AMD64'",
    "sys_platform == 'linux' and platform_machine == 'x86_64'",
    "sys_platform == 'darwin' and platform_machine == 'arm64'",
]
conflicts = [
    [{ extra = "cpu" }, { extra = "cuda118" }, { extra = "cuda128" }, { extra = "cuda130" }],
]

[tool.uv.sources]
torch = [
    { index = "pytorch-cpu", extra = "cpu", marker = "sys_platform != 'darwin'" },
    { index = "pytorch-cu118", extra = "cuda118" },
    { index = "pytorch-cu128", extra = "cuda128" },
    { index = "pytorch-cu130", extra = "cuda130" },
]
torchvision = [
    { index = "pytorch-cpu", extra = "cpu", marker = "sys_platform != 'darwin'" },
    { index = "pytorch-cu118", extra = "cuda118" },
    { index = "pytorch-cu128", extra = "cuda128" },
    { index = "pytorch-cu130", extra = "cuda130" },
]

[[tool.uv.index]]
name = "pytorch-cpu"
url = "https://download.pytorch.org/whl/cpu"
explicit = true

[[tool.uv.index]]
name = "pytorch-cu118"
url = "https://download.pytorch.org/whl/cu118"
explicit = true

[[tool.uv.index]]
name = "pytorch-cu128"
url = "https://download.pytorch.org/whl/cu128"
explicit = true

[[tool.uv.index]]
name = "pytorch-cu130"
url = "https://download.pytorch.org/whl/cu130"
explicit = true

[tool.pytest.ini_options]
testpaths = ["tests"]

[tool.ruff]
line-length = 100
extend-exclude = ["legacy", "docs", "logs"]
```

`tests/test_install.py`

```python
"""The installed SLEAP tools start, and SLEAP can predict on a video."""

import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
import sleap_io

DATA = Path(__file__).parent / "data"


def run_tool(name: str, *args: str) -> str:
    """Run a command line tool from this environment and return what it printed."""
    tool = shutil.which(name, path=str(Path(sys.executable).parent))
    assert tool, f"{name} is not installed"
    result = subprocess.run(
        [tool, *args],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout


@pytest.mark.parametrize("tool", ["sleap", "sio", "sleap-nn"])
def test_tool_starts(tool: str) -> None:
    run_tool(tool, "--help")


def test_old_unet_model_predicts(tmp_path: Path) -> None:
    output = tmp_path / "robot.slp"
    run_tool(
        "sleap",
        "predict",
        "--data_path", str(DATA / "small_robot_3_frame.mp4"),
        "--model_paths", str(DATA / "minimal_robot.UNet.single_instance"),
        "--output_path", str(output),
        "--device", "cpu",
    )  # fmt: skip

    labels = sleap_io.load_slp(output, open_videos=False)

    points = np.array([frame.instances[0].numpy() for frame in labels])
    expected = [
        [[320.27, 33.34], [311.88, 136.38]],
        [[311.66, 55.23], [312.26, 144.03]],
        [[312.52, 47.60], [304.44, 136.21]],
    ]
    np.testing.assert_allclose(points, expected, atol=0.5)
```

`.github/workflows/tests.yml`

```yaml
name: Tests

on:
  push:
    branches: [update_dev]
  workflow_dispatch:

permissions:
  contents: read

jobs:
  test:
    strategy:
      fail-fast: false
      matrix:
        # xcode-27 is GitHub's Apple Silicon machine with macOS 27.
        os: [windows-latest, ubuntu-latest, xcode-27]
    runs-on: ${{ matrix.os }}
    timeout-minutes: 30
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
      - uses: astral-sh/setup-uv@36300bab3f61b84e19f32b6bd26b7897f3c7e951 # v10.4.2
      - name: Install the graphics library SLEAP needs
        if: runner.os == 'Linux'
        run: sudo apt-get update && sudo apt-get install -y libegl1
      - run: uv sync --locked --extra cpu
      - run: uv run --no-sync ruff check
      - run: uv run --no-sync ruff format --check
      - run: uv run --no-sync pytest
```

## 11. Next steps
1. **Next action:** recreate the Step 2 draft files from section 10, then make `uv.lock`. That needs `download.pytorch.org`: ask through the environment settings card, or make the lock file on the Windows PC.
2. Run the tests from the locked environment, write a short README that matches the new project, commit to `update_dev`, and push.
3. Check the test results on Windows, Linux and macOS 27 on GitHub, and fix what fails.
4. End Step 2 with a Ponytail review and a report. Wait for the user before Step 3.
5. Steps 3 to 6 as in `docs/PLAN.md`, one at a time, each ending the same way.

## 12. Open questions ⚠️
- Should the model library keep its own copy of each model (recommended, uses disk space) or only store the location? Needed by Step 4.
- For the GPU lock file: allow `download.pytorch.org` in the cloud network settings, or create the file on the Windows PC? Not asked on a card yet.
- Are GitHub Actions switched on for the repo?
- Later: one model of the user's own, old or new, and time on their Mac for the final check.

## 13. Re-attach checklist
- [ ] `docs/PLAN.md`: the full plan. It is in this repo, so a session with the repo has it already.
- [ ] `docs/PLAN_NOTES.md`: the notes on version 5, also in this repo.
- [ ] The mock-up link in section 10: opens only for the user's account.

---
<sub>Audit: 13/13 sections · 13 rules · 5 corrections · 40+ data points · secrets removed: none found · generated by active-memory</sub>
