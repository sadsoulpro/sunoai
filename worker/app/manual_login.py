from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from sqlalchemy import select

from core.config import get_settings
from core.db import SessionLocal, ensure_schema
from core.models import BrowserState

settings = get_settings()
MARKER_NAME = ".manual-login-complete"
PROFILE_LOCK_NAMES = ("SingletonLock", "SingletonSocket", "SingletonCookie")


def clear_stale_profile_locks() -> None:
    """Container restarts can leave Chrome's host-specific lock symlinks behind."""
    for name in PROFILE_LOCK_NAMES:
        (settings.browser_profile_dir / name).unlink(missing_ok=True)


async def set_state(status: str, message: str) -> None:
    async with SessionLocal() as session:
        state = await session.scalar(select(BrowserState).where(BrowserState.id == 1))
        if not state:
            state = BrowserState(id=1)
            session.add(state)
        state.status = status
        state.message = message
        state.updated_at = datetime.now(timezone.utc)
        await session.commit()


async def run() -> None:
    await ensure_schema()
    settings.browser_profile_dir.mkdir(parents=True, exist_ok=True)
    clear_stale_profile_locks()
    await set_state(
        "manual_action",
        "Откройте noVNC, войдите в Suno через обычный Chrome и полностью закройте окно Chrome",
    )
    process = await asyncio.create_subprocess_exec(
        "/usr/bin/google-chrome",
        f"--user-data-dir={settings.browser_profile_dir}",
        "--no-sandbox",
        "--disable-dev-shm-usage",
        "--disable-background-mode",
        "--no-first-run",
        "--no-default-browser-check",
        settings.suno_base_url,
    )
    exit_code = await process.wait()
    if exit_code != 0:
        await set_state("error", f"Обычный Chrome завершился с кодом {exit_code}")
        raise SystemExit(exit_code)
    (settings.browser_profile_dir / MARKER_NAME).write_text("completed\n", encoding="utf-8")
    await set_state("starting", "Ручной вход сохранён, запускаем Playwright worker")


if __name__ == "__main__":
    asyncio.run(run())
