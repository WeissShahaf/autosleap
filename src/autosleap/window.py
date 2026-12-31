"""Open the window: a web page that only this user's own browser can reach."""

import logging
import os
import re
import secrets
import socket
import sys
import threading
import time
import webbrowser
from contextlib import suppress
from pathlib import Path
from typing import BinaryIO

from starlette.requests import HTTPConnection
from starlette.responses import HTMLResponse, PlainTextResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from autosleap.jobs import data_folder

HOST = "127.0.0.1"
OPENER = "open.html"
# A page that goes on to the window. The browser sends the strict cookie only from our own page.
GO_ON = '<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="0; url={url}">'


class Guard:
    """Refuses everyone but the browser that AutoSLEAP opened.

    The window can run commands and read files. Other websites in the same browser and other
    users of this computer can reach its address too, so every request needs the key, also the
    websocket that NiceGUI works through.
    """

    def __init__(self, app: ASGIApp, port: int, key: str) -> None:
        self.app = app
        self.address = f"{HOST}:{port}"
        self.key = key
        self.cookie = f"autosleap-{port}"  # a browser shares cookies between ports

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            return await self.app(scope, receive, send)
        request = HTTPConnection(scope)
        is_websocket = scope["type"] == "websocket"
        origin = request.headers.get("origin")
        ours = request.headers.get("host") == self.address and (
            origin == f"http://{self.address}" or (origin is None and not is_websocket)
        )
        if ours and self._is_key(request.cookies.get(self.cookie)):
            return await self.app(scope, receive, send)
        if is_websocket:
            return await send({"type": "websocket.close", "code": 1008})
        if ours and scope["path"] == "/" and self._is_key(request.query_params.get("key")):
            response = HTMLResponse(GO_ON.format(url="/"))
            response.set_cookie(self.cookie, self.key, httponly=True, samesite="strict")
        else:
            message = "Open AutoSLEAP with the autosleap command, not with this address."
            response = PlainTextResponse(message, status_code=403)
        response.headers["Cache-Control"] = "no-store"
        await response(scope, receive, send)

    def _is_key(self, given: str | None) -> bool:
        return secrets.compare_digest((given or "").encode(), self.key.encode())


def open_window(show: bool = True) -> int:
    """Run the window until it is stopped with Ctrl+C. Returns the exit code."""
    data = data_folder()
    data.mkdir(parents=True, exist_ok=True)
    opener = data / OPENER
    lock = _lock(data / "window.lock")
    if not lock:
        print("AutoSLEAP is already running. Opening its window.")
        if show:
            _open_when_ready(opener)
        return 0
    with lock:
        port, key = _free_port(), secrets.token_urlsafe(32)
        address = f"http://{HOST}:{port}/?key={key}"
        _write_private(opener, GO_ON.format(url=address))
        print(f"AutoSLEAP is running. If no window opens, go to {address}")
        print("Keep this open while you work. To quit, press Ctrl+C.", flush=True)
        if show:
            # Not the address itself: other users can see the command that starts a browser.
            threading.Thread(target=_open_when_ready, args=[opener], daemon=True).start()
        try:
            _serve(port, key)
        finally:
            with suppress(OSError):
                opener.unlink()
    return 0


def _serve(port: int, key: str) -> None:
    from nicegui import app, ui  # slow to import

    from autosleap.pages import register
    from autosleap.session import Session

    session = Session()
    register(session)
    app.add_middleware(Guard, port=port, key=key)
    logging.getLogger("asyncio").addFilter(_is_worth_showing)
    try:
        ui.run(
            host=HOST,
            port=port,
            title="AutoSLEAP",
            reload=False,
            show=False,
            show_welcome_message=False,
            timeout_graceful_shutdown=3,  # a tab that is still open must not keep it running
        )
    except KeyboardInterrupt:
        pass  # the way to quit
    finally:
        if session.busy:
            print("Stopping the runs. Results that are finished stay.", flush=True)
        session.close()


def _is_worth_showing(record: logging.LogRecord) -> bool:
    # Windows reports this whenever a tab is closed or loaded again.
    return not (record.exc_info and isinstance(record.exc_info[1], ConnectionResetError))


def _lock(path: Path) -> BinaryIO | None:
    """Keep a file locked until it is closed or this process ends. None if another one has it."""
    file = path.open("ab")
    try:
        if sys.platform == "win32":
            import msvcrt

            file.seek(0)
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        file.close()
        return None
    return file


def _free_port() -> int:
    with socket.socket() as found:
        found.bind((HOST, 0))
        return found.getsockname()[1]


def _write_private(path: Path, text: str) -> None:
    """Write a file that other users can't read. On Windows the folder is private already."""
    path.unlink(missing_ok=True)
    with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as file:
        file.write(text)


def _open_when_ready(opener: Path) -> None:
    """Open the window once it answers. The program that serves it can still be starting."""
    for _ in range(300):
        with suppress(OSError):
            port = re.search(rf"{HOST}:(\d+)", opener.read_text())
            if port:
                with socket.create_connection((HOST, int(port[1])), timeout=1):
                    webbrowser.open(opener.as_uri())
                    return
        time.sleep(0.1)
