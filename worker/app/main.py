from __future__ import annotations

import asyncio
import json
import logging
import re
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path

from redis.asyncio import Redis
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from core.config import get_settings
from core.db import SessionLocal, ensure_schema
from core.models import Artist, BrowserState, GenerationJob, JobStatus, Track
from worker.app.suno import ManualActionRequired, SunoAutomation

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("sunostreamer-worker")
settings = get_settings()


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def safe_name(value: str) -> str:
    name = re.sub(r"[^a-zA-Z0-9а-яА-ЯёЁ]+", "-", value).strip("-").lower()
    return name[:100] or "untitled"


def validate_wav(path: Path) -> None:
    with path.open("rb") as stream:
        header = stream.read(12)
    if len(header) != 12 or header[:4] != b"RIFF" or header[8:12] != b"WAVE":
        raise RuntimeError("Скачанный файл не является оригинальным WAV")


async def update_browser(status: str, message: str, screenshot: Path | None = None) -> None:
    async with SessionLocal() as session:
        state = await session.get(BrowserState, 1)
        if not state:
            state = BrowserState(id=1)
            session.add(state)
        state.status = status
        state.message = message
        state.screenshot_path = str(screenshot) if screenshot else None
        state.updated_at = utcnow()
        await session.commit()


async def process_job(job_id: uuid.UUID, automation: SunoAutomation) -> None:
    async with SessionLocal() as session:
        job = await session.scalar(select(GenerationJob).where(GenerationJob.id == job_id).options(selectinload(GenerationJob.artist)))
        if not job or job.status != JobStatus.QUEUED.value:
            return
        job.status = JobStatus.GENERATING.value
        job.started_at = utcnow()
        await session.commit()
        artist_id = job.artist_id
        completed = job.completed_tracks
        requested = job.requested_tracks

    try:
        while completed < requested:
            async with SessionLocal() as session:
                artist = await session.get(Artist, artist_id)
                if not artist:
                    raise RuntimeError("Артист удалён")
                existing = await session.scalar(select(func.count(Track.id)).where(Track.artist_id == artist.id)) or 0
                sequence = existing + 1

            generated_files = await automation.generate(artist, sequence)
            for generated in generated_files:
                validate_wav(generated.path)

            async with SessionLocal() as session:
                job = await session.get(GenerationJob, job_id)
                job.status = JobStatus.DOWNLOADING.value
                await session.commit()

            artist_folder = settings.data_root / "artists" / artist.storage_folder
            artist_folder.mkdir(parents=True, exist_ok=True)
            for offset, generated in enumerate(generated_files):
                item_sequence = sequence + offset
                file_name = f"{item_sequence:03d}-{safe_name(generated.title)}.wav"
                destination = artist_folder / file_name
                shutil.move(str(generated.path), destination)

                async with SessionLocal() as session:
                    job = await session.get(GenerationJob, job_id)
                    session.add(Track(artist_id=artist.id, job_id=job.id, title=generated.title, file_name=file_name, file_path=str(destination), file_size=destination.stat().st_size))
                    job.completed_tracks += 1
                    completed = job.completed_tracks
                    job.status = JobStatus.GENERATING.value if completed < job.requested_tracks else JobStatus.DOWNLOADED.value
                    if completed >= job.requested_tracks:
                        job.finished_at = utcnow()
                    await session.commit()
        await update_browser("ready", "Suno авторизован, worker готов" if settings.suno_automation_mode != "mock" else "Mock-режим: конвейер готов к тестовой генерации")
    except ManualActionRequired as exc:
        screenshot = await automation.screenshot(str(job_id))
        async with SessionLocal() as session:
            job = await session.get(GenerationJob, job_id)
            job.status = JobStatus.MANUAL_ACTION.value
            job.error_message = str(exc)
            job.screenshot_path = str(screenshot) if screenshot else None
            await session.commit()
        await update_browser("manual_action", str(exc), screenshot)
    except Exception as exc:
        log.exception("Job %s failed", job_id)
        screenshot = await automation.screenshot(str(job_id))
        async with SessionLocal() as session:
            job = await session.get(GenerationJob, job_id)
            if job:
                job.status = JobStatus.ERROR.value
                job.error_message = str(exc)[:2000]
                job.screenshot_path = str(screenshot) if screenshot else None
                job.finished_at = utcnow()
                await session.commit()


async def run() -> None:
    await ensure_schema()
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    automation = SunoAutomation()
    try:
        await automation.start()
        status, message = await automation.auth_status()
        await update_browser(status, message)
        log.info("Worker started in %s mode", settings.suno_automation_mode)
        while True:
            item = await redis.brpop(settings.queue_key, timeout=10)
            if not item:
                if settings.suno_automation_mode != "mock":
                    status, message = await automation.auth_status()
                    await update_browser(status, message)
                continue
            try:
                payload = json.loads(item[1])
                await process_job(uuid.UUID(payload["job_id"]), automation)
            except Exception:
                log.exception("Invalid queue message: %r", item)
    finally:
        await automation.close()
        await redis.aclose()


if __name__ == "__main__":
    asyncio.run(run())
