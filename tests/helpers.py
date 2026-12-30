"""Opens the window in a test, without a browser."""

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from nicegui.testing.user_simulation import user_simulation

from autosleap.pages import register
from autosleap.session import Session


@asynccontextmanager
async def opened(data: Path):
    """The window with this data folder, without its guard, which test_window.py tests."""
    async with user_simulation() as user:
        session = Session(data)
        register(session)
        try:
            await until(lambda: session.models_read)
            yield user, session
        finally:
            await asyncio.to_thread(session.close)


async def until(condition, seconds: float = 240) -> None:
    for _ in range(int(seconds * 20)):
        if condition():
            return
        await asyncio.sleep(0.05)
    raise AssertionError("took too long")
