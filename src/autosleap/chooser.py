"""The computer's own window for choosing files and folders.

It runs as a program of its own, because Qt wants the main thread, which the web server has. It
knows network drives and recent places, which a page in the browser can't.
"""

import json
import subprocess
import sys

VIDEOS = "Videos (*.mp4 *.avi *.mov *.mj2 *.mkv *.seq *.h5 *.hdf5 *.tif *.tiff);;All files (*)"


def choose(what: str, folder: str = "") -> list[str]:
    """Let the person choose `videos`, a `file` or a `folder`. Empty if they cancel."""
    done = subprocess.run(
        [sys.executable, "-m", "autosleap.chooser", what, folder],
        check=False,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        stdin=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if done.returncode:
        raise OSError("The window for choosing files can't open here. Type or paste the path.")
    return json.loads(done.stdout.splitlines()[-1])


def main() -> int:
    """Show the window and print what was chosen."""
    from qtpy.QtCore import Qt
    from qtpy.QtWidgets import QApplication, QFileDialog, QWidget

    what, folder = sys.argv[1:3]
    application = QApplication([])
    title = {"videos": "Add videos", "file": "Choose a file", "folder": "Choose a folder"}[what]
    # An invisible window that stays on top, so the dialog doesn't open behind the browser.
    front = QWidget(None, Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
    front.setWindowOpacity(0)
    front.show()
    front.activateWindow()
    dialog = QFileDialog(front, title, folder, VIDEOS if what == "videos" else "")
    modes = {"videos": "ExistingFiles", "file": "AnyFile", "folder": "Directory"}
    dialog.setFileMode(getattr(QFileDialog.FileMode, modes[what]))
    if what == "file":  # it can be a file to write, and the page asks before replacing one
        dialog.setOption(QFileDialog.Option.DontConfirmOverwrite)
    chosen = dialog.selectedFiles() if dialog.exec() else []
    application.quit()
    print(json.dumps(chosen))
    return 0


if __name__ == "__main__":
    sys.exit(main())
