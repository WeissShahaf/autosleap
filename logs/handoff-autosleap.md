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
| The model library keeps its own copy of each model | "Start Step 4, copy the models, and push to update_dev" (29.12.2026, 09:55 UTC) |
| Step 5 started | "Do all that" (30.12.2026, 10:15 UTC), the answer to "Shall I start Step 5, the window?" |
| `sleap label` runs outside the job queue. Tools asks for a folder each time if no output is given. No command for adding models | Claude's suggestions. By the project assistant's account, "Do all that" accepted them too |
| Step 5 pushed to `update_dev` | "Push" (30.12.2026, 15:31 UTC) |
| Step 6 started | "start work on documentation" (01.01.2027, 10:30 UTC). Samples in the screenshots are Claude's choice |
| "Ponytail" means https://github.com/DietrichGebert/ponytail, rules followed but not installed | Claude's reading, stated in the approved plan |

**Claude's proposals, not confirmed by the user:** one model load per batch, one job at a time, Python 3.13. Adding, converting and comparing models run beside the job queue, so they don't wait for a long batch.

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
- `sleap predict --tracking.tracker` is rejected, because that option doesn't exist. Use `--tracking --tracker bytetrack`.
- `sleap predict` treats `--batch_size` and `--save_embeddings` differently when they are given at all, even with the default value. `Command.arguments(values, explicit={...})` passes a default on purpose.

**Test results** (cloud machine, CPU only)
- One 20-frame prediction through the command line: 6.6 seconds, of which 0.6 was prediction.
- `sleap_nn.load_models(paths, …)` returns an object that can be reused. Reuse gave identical results in 6 runs: top-down, bottom-up and old UNet, each with and without tracking, 2 videos, 20 frames.
- Converter: 7 of 7 SLEAP sample models converted; 6 compared on 20 frames, largest difference 0 pixels; `centered_instance_with_scaling` converted but not compared.
- The sleap-nn 0.3.5 package that the tests download has six of these old models. `centered_instance_with_scaling` isn't in it, so the tests don't cover it. The other six convert, and 5 frames of each give the same points before and after.
- SLEAP only logs a warning when a weight of an old model doesn't fit, and then predicts with random weights in that place. The library and the converter refuse such a model.
- Old bottom-up and centroid models can hold an `OffsetRefinementHead`. The current SLEAP doesn't use it, with the old files or with converted ones. The converter leaves it out. Points can differ slightly from what SLEAP 1.3.3 gave.
- A top-down pair is one centroid model with one `centered_instance` or one `multi_class_topdown` model. SLEAP itself doesn't check that both have the same keypoints. The library does.
- The batch doesn't call `sleap_nn.load_models` directly. Its worker process runs SLEAP's own `predict` command for each video and gives it the model that is loaded already (`load_models` uses the same loader). So every option of `predict` works as in SLEAP, and the results are equal by test, with and without tracking.
- When AutoSLEAP is killed, a SLEAP command goes on until it next prints something, which can take a whole render. The batch worker stops at once, because its input ends. Other commands, such as `train`, don't have this yet.
- SLEAP can't write an `.h5` without any frames. When `--no_empty_frames` is on and nothing is found, the worker exports one empty frame.
- The `.slp` of a batch holds an attribute `autosleap` with the video name, model name, fingerprint and options. It tells later where a result comes from.
- A video in the same folder with the same name and another type changes the result name to `a.avi.model.slp`, also if only one of the two is in the batch.
- A folder is searched for mp4, avi, mov, mj2, mkv and seq files. Tif, png and h5 videos must be chosen one by one, because such files are often something else.
- SLEAP opens `best.ckpt` in a way that can run code hidden in the file. Only add models from people you trust.
- uv resolution passes for Linux, Windows and Apple Silicon on Python 3.12 and 3.13. Nothing has been run on the user's own Mac.
- Windows PC with an NVIDIA RTX 4500 Ada (driver 621.47), 27.12.2026: installed with `cuda130`, `torch.cuda.is_available()` is True, 4 of 4 tests passed, ruff clean.
- GPU prediction there with `sleap predict --device cuda`, old UNet sample model on `small_robot.mp4`: 166 of 166 frames in 9.2 seconds. Points on the 3 frames that the test checks are within 0.01 pixels of its recorded values.
- GPU batch there on 29.12.2026, 3 videos (2766 frames) with 2 models and tracking: 622 seconds for predict, export and render, of which rendering took about 170 (read from the log). Six single `sleap predict` runs took 499 seconds without export and render. So one load per batch saves about 10 seconds per video, which matters most for many short videos. Used GPU memory was 2633 MB before, at most 3367 MB during, and 2623 and 2645 MB after each model.

| Install choice in `uv.lock` | torch | torchvision | Installed and run |
|---|---|---|---|
| `cpu` (Windows, Linux) | 2.16.0+cpu | 0.29.2+cpu | Yes, on GitHub |
| `cuda118` | 2.7.1+cu118 | 0.22.1+cu118 | No |
| `cuda128` | 2.11.0+cu128 | 0.26.0+cu128 | No |
| `cuda130` | 2.14.1+cu130 | 0.29.1+cu130 | Yes, on Windows |
| No extra (Apple Silicon) | 2.16.0 | 0.29.2 | Yes, on GitHub, without the Apple GPU |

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
- PyTorch stopped building for CUDA 12.8 with release 2.12, so the `cuda128` choice will get an older PyTorch. The versions that each choice gets are in the table above. PyPI's Linux build of torch 2.16.0 is `+cu132`.
- SLEAP's own `pyproject.toml` offers CUDA 11.8, 12.8 and 13.0, which the draft follows.
- GitHub Actions are switched on. The `xcode-27` job of the first run was cancelled on 28.12.2026, because GitHub had no free machine. The second run got one.
- Runner label `xcode-27` gives macOS 27 on GitHub. SLEAP's own tests turn the Apple GPU off on hosted Macs.
- On a Mac, macOS prints a long warning that starts with `objc` and says `Class AVFFrameReceiver is implemented in both`. Two installed packages bring their own copy of the same video library class. It did no harm in the tests so far. Watch for it in the check on the user's Mac.
- SLEAP breaks its messages at 80 characters, and on Linux it can print colour codes into a pipe. The job runner sets `COLUMNS` and removes the codes.
- NiceGUI listens on `0.0.0.0` by default outside native mode. Set the host to `127.0.0.1`.
- Old model settings can state the wrong number of colour channels. Read it from the `.h5` weights.

## 9. People, terms & names
- **People:** the user: repo owner and only decision maker.
- **Terms & nicknames:** Ponytail = a rule set for writing only the code a task needs; top-down model = two folders, one centroid and one centered-instance; "cache models" = how the app stores and reuses models.
- **Names in use:** results are `video.model.slp`, `.h5` and `.mp4` in a `tracked` folder beside the video; pages are Batch, Models, Tools and Jobs; commands are `autosleap` for the window and `autosleap run`; package folder `src/autosleap/`.

## 10. Work state
| Item | Status | Version / location | Notes |
|---|---|---|---|
| Plan | Version 5, in use | `docs/PLAN.md` | Status line updated. The card for the whole plan was declined, and steps are approved one at a time |
| Plan notes | Saved | `docs/PLAN_NOTES.md` | Written before the mock-up was approved |
| Step 0, audit | Done | `docs/PLAN.md` | |
| Step 1, mock-up | Approved 27.12.2026 | `docs/design/`, commit `a287f1a`; https://claude.ai/artifact/MKhrx1XFdb1BXsFkD5zCdz | Saved files match the approved version |
| Step 2, old app to `legacy/` | Done | commit `4331ffc` | Nothing deleted. The old README is `legacy/README.md` |
| Step 2, project files | Committed | `pyproject.toml`, `src/autosleap/`, `tests/`, `README.md` | Tests passed on Linux from a PyPI-only version of the settings, and on Windows from `uv.lock` with `cuda130` |
| Step 2, `uv.lock` | Done | `uv.lock` | Made on the Windows PC. All install choices resolve with the pinned SLEAP versions |
| Step 2, tests on Windows, Linux and macOS 27 | Passed on all three | `.github/workflows/tests.yml`, run 52418095572 on commit `5fdacd6` | From `uv.lock` with `cpu`. On a Mac that installs the version without an extra |
| Step 2, new README | Written | `README.md` | The old one is `legacy/README.md` |
| Step 2, Ponytail review | Done | `tests/conftest.py` | One change: the tests no longer keep the downloaded sample archive |
| Step 3, commands | Written | `src/autosleap/commands.py`, `tests/test_commands.py` | 27 commands, 447 fields, read from the installed packages |
| Step 3, job runner | Written | `src/autosleap/jobs.py`, `tests/test_jobs.py` | Bugs 2, 4 and 7 have tests that fail when the bug is put back. 115 tests passed on the Windows PC on 29.12.2026 |
| Step 3, tests on GitHub | Windows and Linux passed, one test to repeat on macOS 27 | Run 52490723293 on commit `456f961` | Windows and Linux 115 of 115, macOS 27 114 of 115. The Mac failure was a wrong check in the test, which is fixed |
| Step 3, faults found and fixed | Done | Commits `7f70b4d` and `456f961` | Passwords in links were hidden wrongly. SLEAP errors were cut off or held colour codes |
| Step 4, part 1 on GitHub | Windows and Linux passed | Run 52497817288 on commit `aed889a` | The Mac job was cancelled, because GitHub had no free machine |
| Step 4, part 2 on GitHub | Windows and Linux passed | Run 52508318993 on commit `d2dd2c7` | The Mac job was cancelled twice, because GitHub had no free machine. 190 tests passed on the Windows PC |
| Steps 3 and 4 on macOS 27 | Passed | Run 52570838448 on commit `2717731` | All three systems passed. Without the Apple GPU |
| README | Rewritten 29.12.2026 with setup and use instructions | `README.md` | Every command and Python snippet was run on Windows with SLEAP's samples, except installing uv, git and the environment. The install lines were run with `--dry-run`. The window was added on 30.12.2026 |
| Step 4, model library | Written | `src/autosleap/library.py`, `tests/test_library.py` | One folder per model with a `model.json`. SLEAP publishes no old model that isn't UNet, so that test uses a UNet sample with changed settings |
| Step 4, converter | Written | `src/autosleap/convert.py`, `tests/test_convert.py` | 160 tests in all passed on the Windows PC on 29.12.2026 |
| Step 4, batch and `autosleap run` | Written | `src/autosleap/batch.py`, `worker.py`, `cli.py`, `tests/test_batch.py`, `tests/test_cli.py` | Bugs 3, 5, 6 and 8 have tests that fail when the bug is put back. Progress stands still while a video is exported and rendered |
| Step 5, part A: Batch and Jobs | Done, pushed 30.12.2026 | `window.py`, `session.py`, `look.py`, `batch_page.py`, `jobs_page.py`, commit `731a260` | 224 tests passed on the Windows PC. GPU batch, reload, cancel, a damaged video, quitting and dark mode tried in the browser |
| Step 5, part B: Models | Done, pushed 30.12.2026 | `models_page.py`, `add_model.py`, commits `b4bf648` and `3956193` | 229 tests passed on the Windows PC |
| Step 5, part C: Tools | Done, pushed 30.12.2026 | `tools.py`, `form.py`, `tools_page.py`, `guard.py`, commits `c253287` and `db9b245` | 254 tests passed on the Windows PC on `c253287`. After the fixes in `db9b245`, 145 tests in five test files passed. Real runs of `trim`, `config`, `train`, `predict` and `download` worked. |
| Step 5, export packages | Done, on GitHub since 31.12.2026 | `pyproject.toml`, `uv.lock`, `tests/test_install.py`, commit `6b78ddd` ("updatees", not made by Claude) | `sleap-nn[export]` adds 6 packages, about 20 MB on Windows, and changes no other version. Run the install line again on other computers |
| Step 5, second review | Done, on GitHub since 31.12.2026, commits `63a2e06`, `e0e6a7e` and `a1983bb` | `jobs.py`, `tools.py`, `tools_page.py`, `batch.py`, `worker.py`, `window.py`, `session.py`, `batch_page.py`, `jobs_page.py` | A result that appears after the question is no longer replaced. A second start waits until the first answers. Slow drives no longer freeze the window. A failed video shows its name, not its path. `predict`, `train`, `config` and `download` clicked through in the browser. All pages compared with the mock-up in light, dark and narrow. Full run on `63a2e06`: 261 passed, 1 skipped, 1 failed because of the order of the tests. That test is fixed, and it and one new test pass in a run of the page and window tests |
| Step 5, Ponytail review | Done | | Forms are built from `commands.py`, so no command has a page of its own. The special cases are in `tools.py` |
| Step 6, documentation | Written 01.01.2027 | `README.md`, `docs/images/` | Made in the cloud, because the Windows PC was offline. Installed fresh on Linux with `uv sync`, and the quick start, adding a top-down pair, a batch, `trim`, converting, a second start and Ctrl+C were done in the window there, without a screen. The pictures come from these runs on SLEAP's samples. The user's own data can replace them later |

**The window**
- `autosleap` without arguments opens it. It listens on `127.0.0.1` only. Every request and the websocket need a random key, and the Host and Origin are checked.
- One `Session` holds the state, and all tabs show it. `runner` does the batch and Tools, `helper` does the work on models.
- `guard.py` starts every SLEAP command from Tools. Its input ends when AutoSLEAP does, also if AutoSLEAP is killed, and then it stops the command and what that started. The batch worker does the same. `sleap label` is the exception and stays open.
- What is typed in Tools is kept in memory only, because it can hold passwords.
- `config` can write two files for a top-down model, although the window names one. Both names are checked before anything is replaced.
- Differences from the mock-up: system font; a Paste a path button; a shared log and Cancel for a whole batch; a Starting state; a converted model is an entry of its own and comparing is a button; one fingerprint per model; Remove, default options and the library folder on Models; File and Folder buttons in the fields; the leftover options of `predict` moved from Tracking to better groups.
- Not checked: the window on Linux and Mac, the terminal for `config` on Linux and Mac, network drives, and TensorRT.

**Mock-up details**
- "Start here" is the whole clickable app. The other seven frames are fixed views of it: Batch finished, Models empty, Models, Tools trim, Tools predict, Jobs, Batch in dark mode.
- All results replay real runs on SLEAP's sample videos. `truncated.mp4` is a sample cut short to get a real error. The entry in brackets is a placeholder for an old model that isn't UNet.
- These don't do anything yet: Add videos, Add a folder, Run in Tools, and the Batch option fields.
- Checked in light and dark mode at desktop size, not on a phone.

**Trial converter** (worked on all seven samples; replaced by `src/autosleap/convert.py`)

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

The tests download SLEAP's sample models from the sleap-nn 0.3.5 package on PyPI, so no sample files are stored in this repo.

## 11. Next steps
1. **Next action:** the two checks that need the user: a run with a model of their own, and the check on their Apple Silicon Mac (install, a prediction on the Apple GPU, SLEAP's labelling window).
2. Pull `update_dev` on the Windows PC before working there. The commit for Step 6 was made elsewhere.

## 12. Open questions
- Shall the screenshots in the README show the user's own data instead of SLEAP's samples?
- Later: one model of the user's own, old or new, and time on their Mac for the final check.

## 13. Re-attach checklist
- [ ] `docs/PLAN.md`: the full plan. It is in this repo, so a session with the repo has it already.
- [ ] `docs/PLAN_NOTES.md`: the notes on version 5, also in this repo.
- [ ] The mock-up link in section 10: opens only for the user's account.

---
<sub>Audit: 13/13 sections · 13 rules · 5 corrections · 40+ data points · secrets removed: none found · generated by active-memory</sub>
