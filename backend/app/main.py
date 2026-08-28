from __future__ import annotations

import json
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Response, status
from fastapi.responses import FileResponse
from pwdlib import PasswordHash
from redis.asyncio import Redis
from sqlalchemy import desc, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from backend.app.auth import COOKIE_NAME, make_token, require_owner
from backend.app.schemas import (
    ArtistCreate,
    ArtistOut,
    ArtistUpdate,
    BrowserStateOut,
    GenerateRequest,
    JobOut,
    LoginRequest,
    TrackOut,
)
from core.config import get_settings
from core.db import SessionLocal, ensure_schema
from core.models import Artist, BrowserState, GenerationJob, JobStatus, Owner, Track

settings = get_settings()
hasher = PasswordHash.recommended()
redis = Redis.from_url(settings.redis_url, decode_responses=True)


async def seed_database() -> None:
    async with SessionLocal() as session:
        owner = await session.scalar(select(Owner).limit(1))
        if not owner:
            session.add(Owner(email=settings.admin_email.lower(), password_hash=hasher.hash(settings.admin_password)))
        state = await session.get(BrowserState, 1)
        if not state:
            session.add(BrowserState(id=1, status="starting", message="Ожидаем запуск Chromium"))
        if not await session.scalar(select(Artist).limit(1)):
            session.add_all([
                Artist(name="lofikillah", slug="lofikillah", style_prompt="Warm lo-fi hip-hop, dusty drums, mellow jazz chords, vinyl texture, intimate late-night atmosphere", generation_rules="Instrumental, no vocals, relaxed groove", bpm_min=70, bpm_max=86, instrumental=True, default_track_count=5, storage_folder="lofikillah"),
                Artist(name="passion idiom", slug="passion-idiom", style_prompt="Organic deep house and melodic house, warm bass, subtle percussion, spacious pads, emotional progression", generation_rules="Instrumental, sophisticated club mix, gradual arrangement", bpm_min=116, bpm_max=124, instrumental=True, default_track_count=5, storage_folder="passion-idiom"),
                Artist(name="Dancability", slug="dancability", style_prompt="Energetic modern EDM, powerful synth hooks, festival-ready drums, polished electronic production", generation_rules="Instrumental, strong build and drop, memorable lead", bpm_min=126, bpm_max=132, instrumental=True, default_track_count=5, storage_folder="dancability"),
            ])
        await session.commit()


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings.data_root.mkdir(parents=True, exist_ok=True)
    await ensure_schema()
    await seed_database()
    yield
    await redis.aclose()


app = FastAPI(title="SunoStreamer API", version="0.1.0", lifespan=lifespan)


def artist_out(artist: Artist) -> ArtistOut:
    return ArtistOut.model_validate(artist)


def job_out(job: GenerationJob) -> JobOut:
    return JobOut(
        **{key: getattr(job, key) for key in ("id", "artist_id", "status", "requested_tracks", "completed_tracks", "error_message", "screenshot_path", "created_at", "started_at", "finished_at")},
        artist_name=job.artist.name,
    )


def track_out(track: Track) -> TrackOut:
    return TrackOut(
        **{key: getattr(track, key) for key in ("id", "artist_id", "job_id", "title", "file_name", "file_size", "created_at")},
        artist_name=track.artist.name,
    )


def safe_folder(value: str) -> str:
    folder = Path(value).name
    if folder in {"", ".", ".."}:
        raise HTTPException(422, "Некорректная папка хранения")
    return folder


async def enqueue(job_id: UUID) -> None:
    await redis.lpush(settings.queue_key, json.dumps({"job_id": str(job_id)}))


@app.get("/api/health")
async def health():
    return {"ok": True}


@app.post("/api/auth/login")
async def login(payload: LoginRequest, response: Response):
    async with SessionLocal() as session:
        owner = await session.scalar(select(Owner).where(Owner.email == payload.email.lower()))
        if not owner or not hasher.verify(payload.password, owner.password_hash):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Неверный email или пароль")
    response.set_cookie(COOKIE_NAME, make_token(owner.email), httponly=True, secure=settings.cookie_secure, samesite="strict", max_age=settings.jwt_ttl_hours * 3600, path="/")
    return {"email": owner.email}


@app.post("/api/auth/logout")
async def logout(response: Response):
    response.delete_cookie(COOKIE_NAME, path="/")
    return {"ok": True}


@app.get("/api/auth/me")
async def me(email: str = Depends(require_owner)):
    return {"email": email}


@app.get("/api/artists", response_model=list[ArtistOut])
async def list_artists(_: str = Depends(require_owner)):
    async with SessionLocal() as session:
        return [artist_out(item) for item in (await session.scalars(select(Artist).order_by(Artist.created_at))).all()]


@app.post("/api/artists", response_model=ArtistOut, status_code=201)
async def create_artist(payload: ArtistCreate, _: str = Depends(require_owner)):
    artist = Artist(**payload.model_dump(exclude={"storage_folder"}), storage_folder=safe_folder(payload.storage_folder or payload.slug))
    async with SessionLocal() as session:
        session.add(artist)
        try:
            await session.commit()
        except IntegrityError as exc:
            raise HTTPException(409, "Артист с таким slug уже существует") from exc
        await session.refresh(artist)
    (settings.data_root / "artists" / artist.storage_folder).mkdir(parents=True, exist_ok=True)
    return artist_out(artist)


@app.put("/api/artists/{artist_id}", response_model=ArtistOut)
async def update_artist(artist_id: UUID, payload: ArtistUpdate, _: str = Depends(require_owner)):
    async with SessionLocal() as session:
        artist = await session.get(Artist, artist_id)
        if not artist:
            raise HTTPException(404, "Артист не найден")
        values = payload.model_dump(exclude={"storage_folder"})
        values["storage_folder"] = safe_folder(payload.storage_folder or payload.slug)
        for key, value in values.items():
            setattr(artist, key, value)
        try:
            await session.commit()
        except IntegrityError as exc:
            raise HTTPException(409, "Артист с таким slug уже существует") from exc
        await session.refresh(artist)
        return artist_out(artist)


@app.delete("/api/artists/{artist_id}", status_code=204)
async def delete_artist(artist_id: UUID, _: str = Depends(require_owner)):
    async with SessionLocal() as session:
        artist = await session.scalar(select(Artist).where(Artist.id == artist_id).options(selectinload(Artist.tracks)))
        if not artist:
            raise HTTPException(404, "Артист не найден")
        for track in artist.tracks:
            path = checked_data_path(track.file_path)
            if path.exists():
                path.unlink()
        await session.delete(artist)
        await session.commit()


@app.post("/api/artists/{artist_id}/generate", response_model=JobOut, status_code=202)
async def generate(artist_id: UUID, payload: GenerateRequest, _: str = Depends(require_owner)):
    async with SessionLocal() as session:
        artist = await session.get(Artist, artist_id)
        if not artist:
            raise HTTPException(404, "Артист не найден")
        job = GenerationJob(artist_id=artist.id, requested_tracks=payload.count * 2)
        session.add(job)
        await session.commit()
        await session.refresh(job)
        job.artist = artist
        result = job_out(job)
    await enqueue(job.id)
    return result


@app.post("/api/generate-all", response_model=list[JobOut], status_code=202)
async def generate_all(_: str = Depends(require_owner)):
    results: list[JobOut] = []
    ids: list[UUID] = []
    async with SessionLocal() as session:
        artists = (await session.scalars(select(Artist).order_by(Artist.created_at))).all()
        jobs: list[GenerationJob] = []
        for artist in artists:
            job = GenerationJob(artist_id=artist.id, requested_tracks=artist.default_track_count * 2)
            job.artist = artist
            session.add(job)
            jobs.append(job)
        await session.flush()
        results = [job_out(job) for job in jobs]
        ids = [job.id for job in jobs]
        await session.commit()
    for job_id in ids:
        await enqueue(job_id)
    return results


@app.get("/api/jobs", response_model=list[JobOut])
async def list_jobs(limit: int = 50, _: str = Depends(require_owner)):
    async with SessionLocal() as session:
        query = select(GenerationJob).options(selectinload(GenerationJob.artist)).order_by(desc(GenerationJob.created_at)).limit(min(limit, 200))
        return [job_out(item) for item in (await session.scalars(query)).all()]


@app.post("/api/jobs/{job_id}/retry", response_model=JobOut, status_code=202)
async def retry_job(job_id: UUID, _: str = Depends(require_owner)):
    async with SessionLocal() as session:
        job = await session.scalar(select(GenerationJob).where(GenerationJob.id == job_id).options(selectinload(GenerationJob.artist)))
        if not job:
            raise HTTPException(404, "Задача не найдена")
        if job.status not in {JobStatus.ERROR.value, JobStatus.MANUAL_ACTION.value}:
            raise HTTPException(409, "Повторить можно только остановленную задачу")
        job.status = JobStatus.QUEUED.value
        job.error_message = None
        job.screenshot_path = None
        job.finished_at = None
        await session.commit()
        result = job_out(job)
    await enqueue(job.id)
    return result


@app.get("/api/tracks", response_model=list[TrackOut])
async def list_tracks(limit: int = 100, _: str = Depends(require_owner)):
    async with SessionLocal() as session:
        query = select(Track).options(selectinload(Track.artist)).order_by(desc(Track.created_at)).limit(min(limit, 500))
        return [track_out(item) for item in (await session.scalars(query)).all()]


def checked_data_path(raw_path: str) -> Path:
    root = settings.data_root.resolve()
    target = Path(raw_path).resolve()
    if root not in target.parents:
        raise HTTPException(403, "Недопустимый путь")
    return target


@app.get("/api/tracks/{track_id}/audio")
async def get_track(track_id: UUID, download: bool = False, _: str = Depends(require_owner)):
    async with SessionLocal() as session:
        track = await session.get(Track, track_id)
        if not track:
            raise HTTPException(404, "Трек не найден")
        path = checked_data_path(track.file_path)
        if not path.exists():
            raise HTTPException(410, "WAV отсутствует на диске")
        disposition = "attachment" if download else "inline"
        return FileResponse(path, media_type="audio/wav", filename=track.file_name, content_disposition_type=disposition)


@app.delete("/api/tracks/{track_id}", status_code=204)
async def delete_track(track_id: UUID, _: str = Depends(require_owner)):
    async with SessionLocal() as session:
        track = await session.get(Track, track_id)
        if not track:
            raise HTTPException(404, "Трек не найден")
        path = checked_data_path(track.file_path)
        if path.exists():
            path.unlink()
        await session.delete(track)
        await session.commit()


@app.get("/api/browser", response_model=BrowserStateOut)
async def browser_state(_: str = Depends(require_owner)):
    async with SessionLocal() as session:
        state = await session.get(BrowserState, 1)
        if not state:
            raise HTTPException(503, "Worker ещё не запускался")
        return BrowserStateOut.model_validate(state)


@app.get("/api/screenshots/{name}")
async def screenshot(name: str, _: str = Depends(require_owner)):
    path = checked_data_path(str(settings.screenshot_dir / Path(name).name))
    if not path.exists():
        raise HTTPException(404, "Скриншот не найден")
    return FileResponse(path, media_type="image/png")
