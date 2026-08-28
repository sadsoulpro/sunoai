from __future__ import annotations

import asyncio
import shutil
import sys
import uuid

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from core.config import get_settings
from core.db import SessionLocal, ensure_schema
from core.models import GenerationJob, JobStatus, Track
from worker.app.main import safe_name, utcnow, validate_wav
from worker.app.suno import SunoAutomation


async def run(job_id: uuid.UUID, song_urls: list[str]) -> None:
    if len(song_urls) != 2:
        raise SystemExit("Передайте ровно две ссылки Suno")
    await ensure_schema()
    async with SessionLocal() as session:
        job = await session.scalar(
            select(GenerationJob)
            .where(GenerationJob.id == job_id)
            .options(selectinload(GenerationJob.artist))
        )
        if not job:
            raise SystemExit("Задача не найдена")
        if job.completed_tracks:
            raise SystemExit("У задачи уже есть скачанные треки")
        artist = job.artist

    settings = get_settings()
    automation = SunoAutomation()
    await automation.start()
    try:
        generated = []
        for song_url in song_urls:
            assert automation.page
            song_id = song_url.rstrip("/").rsplit("/", 1)[-1]
            row = automation.page.locator(".clip-row").filter(
                has=automation.page.locator(f'a[href*="{song_id}"]')
            ).first
            await row.wait_for(state="visible", timeout=30_000)
            title = await automation._read_title(row, artist, len(generated) + 1)
            path = await automation._download_wav(row, title)
            validate_wav(path)
            generated.append((title, path))

        artist_folder = settings.data_root / "artists" / artist.storage_folder
        artist_folder.mkdir(parents=True, exist_ok=True)
        async with SessionLocal() as session:
            job = await session.get(GenerationJob, job_id)
            for sequence, (title, path) in enumerate(generated, start=1):
                file_name = f"{sequence:03d}-{safe_name(title)}.wav"
                destination = artist_folder / file_name
                shutil.move(str(path), destination)
                session.add(
                    Track(
                        artist_id=artist.id,
                        job_id=job.id,
                        title=title,
                        file_name=file_name,
                        file_path=str(destination),
                        file_size=destination.stat().st_size,
                    )
                )
            job.requested_tracks = 2
            job.completed_tracks = 2
            job.status = JobStatus.DOWNLOADED.value
            job.error_message = None
            job.screenshot_path = None
            job.finished_at = utcnow()
            await session.commit()
    finally:
        await automation.close()


if __name__ == "__main__":
    asyncio.run(run(uuid.UUID(sys.argv[1]), sys.argv[2:]))
