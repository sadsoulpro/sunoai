from __future__ import annotations

import asyncio
import math
import random
import re
import struct
import wave
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from playwright.async_api import BrowserContext, Locator, Page, Playwright, TimeoutError as PlaywrightTimeoutError, async_playwright

from core.config import get_settings
from core.models import Artist
from worker.app.selectors import SELECTORS

settings = get_settings()


class ManualActionRequired(RuntimeError):
    pass


@dataclass
class GeneratedFile:
    title: str
    path: Path


class SunoAutomation:
    def __init__(self) -> None:
        self.playwright: Playwright | None = None
        self.context: BrowserContext | None = None
        self.page: Page | None = None

    async def start(self) -> None:
        settings.browser_profile_dir.mkdir(parents=True, exist_ok=True)
        settings.browser_download_dir.mkdir(parents=True, exist_ok=True)
        settings.screenshot_dir.mkdir(parents=True, exist_ok=True)
        if settings.suno_automation_mode == "mock":
            return
        for lock_name in ("SingletonLock", "SingletonSocket", "SingletonCookie"):
            (settings.browser_profile_dir / lock_name).unlink(missing_ok=True)
        self.playwright = await async_playwright().start()
        chrome_path = Path("/usr/bin/google-chrome")
        self.context = await self.playwright.chromium.launch_persistent_context(
            str(settings.browser_profile_dir),
            executable_path=str(chrome_path) if chrome_path.exists() else None,
            headless=settings.browser_headless,
            accept_downloads=True,
            downloads_path=str(settings.browser_download_dir),
            viewport={"width": 1440, "height": 900},
            args=["--disable-dev-shm-usage", "--no-sandbox"],
        )
        self.page = self.context.pages[0] if self.context.pages else await self.context.new_page()
        await self.page.goto(f"{settings.suno_base_url}/create", wait_until="domcontentloaded")

    async def close(self) -> None:
        if self.context:
            await self.context.close()
        if self.playwright:
            await self.playwright.stop()

    async def auth_status(self) -> tuple[str, str]:
        if settings.suno_automation_mode == "mock":
            return "ready", "Mock-режим: конвейер готов к тестовой генерации"
        assert self.page
        if await self.page.locator(SELECTORS["challenge"]).count():
            return "manual_action", "Suno показывает проверку. Откройте ручной браузер."
        if await self.page.locator(SELECTORS["login"]).count():
            return "login_required", "Требуется ручной вход в Suno"
        return "ready", "Suno авторизован, worker готов"

    async def generate(self, artist: Artist, sequence: int) -> list[GeneratedFile]:
        if settings.suno_automation_mode == "mock":
            return await self._mock_generate(artist, sequence)
        assert self.page
        status, message = await self.auth_status()
        if status != "ready":
            raise ManualActionRequired(message)
        prompt = self._build_prompt(artist)
        links_before = set(
            await self.page.locator(".clip-row a[href*='/song/']").evaluate_all(
                "els => els.map(e => e.getAttribute('href')).filter(Boolean)"
            )
        )
        advanced = self.page.get_by_text("Advanced", exact=True).first
        try:
            await advanced.wait_for(state="visible", timeout=30_000)
        except PlaywrightTimeoutError:
            raise RuntimeError("Не найдена вкладка Advanced. Вероятно, интерфейс Suno изменился.")
        await advanced.click()
        lyrics = await self._find_lyrics_input()
        if lyrics is None:
            raise RuntimeError("Не найдено поле Lyrics. Вероятно, интерфейс Suno изменился.")
        await lyrics.fill("[instrumental]")
        await lyrics.press("Escape")
        style = await self._find_style_input()
        if style is None:
            raise RuntimeError("Не найдено поле Style. Вероятно, интерфейс Suno изменился.")
        await style.fill(prompt)
        await style.press("Escape")
        await self._set_instrumental(artist.instrumental)
        create = self.page.locator(SELECTORS["create_button"]).first
        if not await create.count():
            raise RuntimeError("Не найдена кнопка Create")
        await create.click()
        cards = await self._wait_for_tracks(links_before)
        generated: list[GeneratedFile] = []
        for offset, card in enumerate(cards):
            title = await self._read_title(card, artist, sequence + offset)
            path = await self._download_wav(card, title)
            generated.append(GeneratedFile(title=title, path=path))
        return generated

    async def _find_lyrics_input(self) -> Locator | None:
        assert self.page
        heading = self.page.get_by_text("Lyrics", exact=True).first
        try:
            await heading.wait_for(state="visible", timeout=15_000)
        except PlaywrightTimeoutError:
            return None
        panel = heading.locator("xpath=ancestor::*[.//textarea][1]")
        field = panel.locator("textarea:visible").first
        return field if await field.count() else None

    async def _find_style_input(self) -> Locator | None:
        assert self.page
        heading = self.page.get_by_text("Styles", exact=True).first
        try:
            await heading.wait_for(state="visible", timeout=15_000)
        except PlaywrightTimeoutError:
            return None
        panel = heading.locator("xpath=ancestor::*[.//textarea][1]")
        field = panel.locator("textarea:visible").first
        if await field.count():
            return field
        fields = self.page.locator(SELECTORS["style_input"])
        if await fields.count():
            return fields.last
        return None

    def _build_prompt(self, artist: Artist) -> str:
        parts = [artist.style_prompt.strip()]
        if artist.generation_rules.strip():
            parts.append(artist.generation_rules.strip())
        if artist.bpm_min and artist.bpm_max:
            parts.append(f"{random.randint(artist.bpm_min, artist.bpm_max)} BPM")
        return ". ".join(parts)

    async def _set_instrumental(self, desired: bool) -> None:
        assert self.page
        control = self.page.locator(SELECTORS["instrumental_button"]).first
        if not await control.count():
            if desired:
                raise RuntimeError("Не найден переключатель Instrumental")
            return
        checked = await control.get_attribute("aria-checked")
        pressed = await control.get_attribute("aria-pressed")
        current = checked == "true" or pressed == "true"
        if current != desired:
            try:
                await control.click(timeout=5_000)
            except PlaywrightTimeoutError:
                await control.click(force=True)

    async def _wait_for_tracks(self, links_before: set[str]) -> list[Locator]:
        assert self.page
        deadline = asyncio.get_running_loop().time() + settings.suno_generation_timeout_seconds
        while asyncio.get_running_loop().time() < deadline:
            status, message = await self.auth_status()
            if status != "ready":
                raise ManualActionRequired(message)
            cards = self.page.locator(SELECTORS["track_card"])
            ready: list[Locator] = []
            for index in range(await cards.count()):
                card = cards.nth(index)
                link = card.locator("a[href*='/song/']").first
                href = await link.get_attribute("href") if await link.count() else None
                text = (await card.inner_text()).strip()
                if href and href not in links_before and re.search(r"\b\d+:\d{2}\b", text):
                    ready.append(card)
            if len(ready) >= 2:
                return ready[:2]
            await asyncio.sleep(10)
        raise TimeoutError("Suno не завершил генерацию двух версий за отведённое время")

    async def _read_title(self, card: Locator, artist: Artist, sequence: int) -> str:
        title_node = card.locator(SELECTORS["track_title"]).first
        if await title_node.count():
            text = (await title_node.inner_text()).strip()
            if text:
                return text[:180]
        return f"{artist.name} track {sequence:03d}"

    async def _download_wav(self, card: Locator, title: str) -> Path:
        assert self.page
        await self.page.keyboard.press("Escape")
        menu = card.locator(SELECTORS["more_button"]).first
        if not await menu.count():
            raise RuntimeError("Не найдено меню трека для скачивания")
        await menu.click()
        download_item = self.page.get_by_text("Download", exact=True).filter(visible=True).last
        if not await download_item.count():
            raise RuntimeError("Не найден пункт Download")
        await download_item.hover()
        wav = self.page.get_by_text("WAV Audio", exact=True).filter(visible=True).last
        if not await wav.count():
            raise RuntimeError("Suno не показывает вариант Original WAV")
        await wav.click()
        dialog = self.page.get_by_role("dialog").filter(has_text="Download WAV Audio").last
        await dialog.wait_for(state="visible", timeout=30_000)
        download_file = dialog.get_by_role("button", name="Download File")
        async with self.page.expect_download(timeout=120_000) as download_info:
            await download_file.click(timeout=120_000)
        download = await download_info.value
        target = settings.browser_download_dir / f"{self._slug(title)}-{datetime.now(timezone.utc).timestamp():.0f}.wav"
        await download.save_as(target)
        return target

    async def screenshot(self, job_id: str) -> Path | None:
        if not self.page:
            return None
        path = settings.screenshot_dir / f"job-{job_id}-{datetime.now(timezone.utc):%Y%m%d-%H%M%S}.png"
        await self.page.screenshot(path=str(path), full_page=True)
        return path

    async def _mock_generate(self, artist: Artist, sequence: int) -> list[GeneratedFile]:
        await asyncio.sleep(1)
        moods = ["Afterglow", "Night Windows", "Soft Current", "Neon Rain", "First Light"]
        generated: list[GeneratedFile] = []
        for offset in range(2):
            item_sequence = sequence + offset
            title = moods[(item_sequence - 1) % len(moods)]
            path = settings.browser_download_dir / f"mock-{artist.slug}-{item_sequence}.wav"
            sample_rate, seconds, frequency = 44_100, 3, 196 + item_sequence * 23
            with wave.open(str(path), "wb") as wav:
                wav.setparams((2, 2, sample_rate, sample_rate * seconds, "NONE", "not compressed"))
                for i in range(sample_rate * seconds):
                    fade = min(1.0, i / 2205, (sample_rate * seconds - i) / 2205)
                    value = int(7000 * fade * math.sin(2 * math.pi * frequency * i / sample_rate))
                    wav.writeframesraw(struct.pack("<hh", value, value))
            generated.append(GeneratedFile(title=title, path=path))
        return generated

    @staticmethod
    def _slug(value: str) -> str:
        value = re.sub(r"[^a-zA-Z0-9а-яА-ЯёЁ]+", "-", value).strip("-").lower()
        return value or "untitled"
