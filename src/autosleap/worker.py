"""The process that runs all videos of a batch with one model. `batch.py` starts it."""

import json
import os
import sys
import threading
from pathlib import Path
from typing import Any

from autosleap.jobs import State, stop


def main() -> int:
    """Do the work from AutoSLEAP, and report on each video."""
    work = read_work()
    _load_model_once()
    failed = 0
    for item in work:
        _report(item, State.RUNNING)
        try:
            found = run_video(item)
        except Exception as error:  # noqa: BLE001 - the other videos must still run
            failed += 1
            _report(item, State.FAILED, _reason(error))
        else:
            _report(item, State.FINISHED, **found)
    if failed:
        message = f"{failed} of {len(work)} videos failed"
        print(json.dumps({"error": True, "message": message}), flush=True)
    return 1 if failed else 0


def read_work() -> Any:
    """Read what to do, and from then on stop when AutoSLEAP does."""
    # Libraries can hang if they look at an input that a thread is waiting on, so it moves.
    # It is never closed, because Windows would wait there for the thread, and so forever.
    pipe = os.dup(0)
    with open(os.devnull) as nothing:
        os.dup2(nothing.fileno(), 0)
    with open(pipe, encoding="utf-8", closefd=False) as lines:
        work = json.loads(lines.readline())
    threading.Thread(target=_stop_with_autosleap, args=[pipe], daemon=True).start()
    return work


def run_video(item: dict[str, Any]) -> dict[str, int]:
    """Predict, export and render one video. Old results stay until the new ones are ready.

    Returns how much was found.
    """
    import h5py
    import sleap_io
    from sleap.cli import cli

    results = [Path(path) for path in item["results"]]
    temporary = [Path(item["temporary"]) / path.name for path in results]
    temporary[0].parent.mkdir(parents=True, exist_ok=True)
    slp, h5, mp4 = temporary
    made = [path for path in temporary if path is slp or path.suffix in item["exports"]]

    labels = cli.commands["predict"].main(item["arguments"], standalone_mode=False)
    with h5py.File(slp, "a") as file:
        file.attrs["autosleap"] = json.dumps(item["record"])
    frames = labels.labeled_frames
    found = {"frames": len(frames), "detections": sum(len(frame.instances) for frame in frames)}
    if not frames:  # SLEAP can't export nothing, but it can export an empty frame
        labels.append(sleap_io.LabeledFrame(video=labels.videos[0], frame_idx=0))
    if h5 in made:
        _report(item, State.RUNNING, step="Exporting")
        sleap_io.save_analysis_h5(labels, str(h5), video=0, labels_path=results[0].as_posix())
    if mp4 in made:
        _report(item, State.RUNNING, step="Making the video")
        # Frames without animals are shown too, or the video would jump.
        sleap_io.render_video(
            labels, mp4, include_unlabeled=item["all_frames"] or None, show_progress=False
        )

    for path in results:
        if path.exists():
            with path.open("r+b"):  # fails now, before anything is replaced, if it is in use
                pass
    # The .slp last: it says where the results come from.
    for new, old in reversed(list(zip(temporary, results, strict=True))):
        if new in made:
            os.replace(new, old)
        else:  # an old one would pass as a result of this run
            old.unlink(missing_ok=True)
    return found


def _load_model_once() -> None:
    """SLEAP's predict command loads the model for every video. Give it the same one again.

    All videos of a process have the same model and options. SLEAP starts tracking afresh for
    every video.
    """
    from sleap_nn.inference.predictor import Predictor

    load = Predictor.from_model_paths
    loaded = []

    def from_model_paths(model_paths: list[str], tracker_config: Any = None, **options: Any):
        if not loaded:
            loaded.append(load(model_paths, **options))
        loaded[0].tracker_config = tracker_config
        return loaded[0]

    Predictor.from_model_paths = staticmethod(from_model_paths)


def _stop_with_autosleap(pipe: int) -> None:
    """The input ends when AutoSLEAP does, even if it was killed."""
    while os.read(pipe, 1024):
        pass
    stop(os.getpid())
    os._exit(1)


def _report(item: dict[str, Any], state: State, reason: str = "", **more: Any) -> None:
    report = {"video": item["video"], "state": state, "reason": reason} | more
    print(f"{item['video']}: {more.get('step') or state} {reason}".rstrip(), flush=True)
    print(json.dumps({"autosleap": report}), flush=True)


def _reason(error: Exception) -> str:
    # Errors about wrong options come from click, which keeps the text in a method.
    text = error.format_message() if hasattr(error, "format_message") else str(error)
    return " ".join(text.split()) or type(error).__name__


if __name__ == "__main__":
    sys.exit(main())
