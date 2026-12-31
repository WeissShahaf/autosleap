"""The window's start and its guard, against a real server."""

import os
import re
import socket
import subprocess
import sys
import threading
import time

import httpx
import pytest
from websockets.exceptions import InvalidStatus
from websockets.sync.client import connect

from autosleap.cli import main

START = "import sys; from autosleap.window import open_window; sys.exit(open_window(show=False))"
SOCKET = "/_nicegui_ws/socket.io/?EIO=4&transport=websocket"
POLLING = "/_nicegui_ws/socket.io/?EIO=4&transport=polling"


def start(folder, code=START):
    """Start the window with its own data folder."""
    names = ("LOCALAPPDATA", "XDG_DATA_HOME", "HOME")
    environment = os.environ | {name: str(folder) for name in names}
    # NiceGUI behaves differently if it finds that a test runs it.
    environment.pop("PYTEST_CURRENT_TEST", None)
    return subprocess.Popen(
        [sys.executable, "-c", code],
        env=environment,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )


@pytest.fixture(scope="module")
def window(tmp_path_factory):
    folder = tmp_path_factory.mktemp("window")
    process = start(folder)
    address, key = re.search(r"(http://\S+)/\?key=(\S+)", process.stdout.readline()).groups()
    for _ in range(600):
        try:
            httpx.get(address)
            break
        except httpx.TransportError:
            assert process.poll() is None, process.stdout.read()
            time.sleep(0.1)
    yield address, key, folder
    process.kill()
    process.communicate()


@pytest.fixture
def cookie(window):
    address, key, _ = window
    answer = httpx.get(f"{address}/?key={key}")
    assert answer.status_code == 200
    header = answer.headers["set-cookie"]
    assert "HttpOnly" in header and "samesite=strict" in header.lower()
    return header.partition(";")[0]


def test_opens_with_the_key_and_then_with_the_cookie(window, cookie):
    page = httpx.get(window[0], headers={"Cookie": cookie})
    assert page.status_code == 200
    assert "AutoSLEAP" in page.text


@pytest.mark.parametrize("path", ["/", "/?key=wrong", "/?key=%C3%A9", POLLING, "/_nicegui/x"])
def test_refuses_without_the_key(window, path):
    assert httpx.get(window[0] + path).status_code == 403


@pytest.mark.parametrize(
    "foreign",
    [{"Host": "evil.example"}, {"Origin": "http://evil.example"}, {"Origin": "null"}],
)
@pytest.mark.parametrize("path", ["/", POLLING])
def test_refuses_another_website_even_with_the_cookie(window, cookie, foreign, path):
    answer = httpx.get(window[0] + path, headers={"Cookie": cookie, **foreign})
    assert answer.status_code == 403


def test_refuses_the_key_from_another_website(window):
    address, key, _ = window
    answer = httpx.get(f"{address}/?key={key}", headers={"Host": "evil.example"})
    assert answer.status_code == 403
    assert "set-cookie" not in answer.headers


def test_websocket_opens_for_our_page_only(window, cookie):
    address, _, _ = window
    url = address.replace("http", "ws") + SOCKET
    with connect(url, origin=address, additional_headers={"Cookie": cookie}) as socket:
        assert socket.recv(timeout=10).startswith("0")
    refused = [
        (address, {}),
        ("http://evil.example", {"Cookie": cookie}),
        (None, {"Cookie": cookie}),
    ]
    for origin, headers in refused:
        with pytest.raises(InvalidStatus) as error:
            connect(url, origin=origin, additional_headers=headers)
        assert error.value.response.status_code == 403


def test_listens_on_this_computer_only(window):
    assert window[0].startswith("http://127.0.0.1:")


def test_second_start_does_not_run_a_second_window(window):
    second = start(window[2])
    output, _ = second.communicate(timeout=60)
    assert second.returncode == 0
    assert "already running" in output


def test_second_start_waits_until_the_first_is_ready(tmp_path, monkeypatch):
    # Imported here, because NiceGUI's page tests unload the package.
    from autosleap.window import GO_ON, _open_when_ready

    opened = []
    monkeypatch.setattr("webbrowser.open", opened.append)
    opener = tmp_path / "open.html"
    with socket.socket() as first:
        first.bind(("127.0.0.1", 0))
        waiting = threading.Thread(target=_open_when_ready, args=[opener])
        waiting.start()
        time.sleep(0.5)
        opener.write_text(GO_ON.format(url=f"http://127.0.0.1:{first.getsockname()[1]}/?key=x"))
        time.sleep(1)
        assert opened == []  # it doesn't answer yet
        first.listen()
        waiting.join(timeout=20)
    assert opened == [opener.as_uri()]


def test_starts_again_after_it_was_killed(tmp_path):
    for _ in range(2):
        process = start(tmp_path)
        assert "AutoSLEAP is running" in process.stdout.readline()
        process.kill()
        process.communicate()


@pytest.mark.skipif(sys.platform == "win32", reason="Windows keeps the user's folder private")
def test_other_users_cannot_read_the_key(window):
    opener = next(window[2].rglob("open.html"))
    assert opener.stat().st_mode & 0o077 == 0


def test_the_command_alone_opens_the_window(monkeypatch):
    monkeypatch.setattr("autosleap.window.open_window", lambda: 7)
    assert main([]) == 7


QUIT = """
import signal, sys, threading, time
from pathlib import Path
from autosleap import session, window
from autosleap.jobs import Job, State

kept = []
make = session.Session.__init__
def remember(self, *given):
    make(self, *given)
    kept.append(self)
session.Session.__init__ = remember

def quit_during_a_job():
    while not kept:
        time.sleep(0.1)
    code = "import sys, time; print('up', flush=True); time.sleep(600)"
    job = kept[0].runner.add(Job([sys.executable, "-c", code]))
    while "up" not in job.lines:
        time.sleep(0.1)
    print("job", job._process.pid, flush=True)
    signal.raise_signal(signal.SIGINT)

threading.Thread(target=quit_during_a_job, daemon=True).start()
code = window.open_window(show=False)
print("ended", code, kept[0].runner.jobs[0].state, flush=True)
"""


def test_ctrl_c_stops_the_job_and_leaves_nothing(tmp_path):
    process = start(tmp_path, QUIT)
    output, _ = process.communicate(timeout=120)
    assert "ended 0 cancelled" in output, output
    assert "Traceback" not in output
    assert not list(tmp_path.rglob("open.html"))
    pid = int(re.search(r"job (\d+)", output)[1])
    assert not is_running(pid)


def is_running(pid):
    if sys.platform == "win32":
        listed = ["tasklist", "/FI", f"PID eq {pid}", "/NH"]
        return str(pid) in subprocess.run(listed, capture_output=True, text=True, check=True).stdout
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True
