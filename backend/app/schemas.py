from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class ArtistBase(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    slug: str = Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=120)
    style_prompt: str = Field(min_length=1, max_length=5000)
    generation_rules: str = Field(default="", max_length=5000)
    bpm_min: int | None = Field(default=None, ge=30, le=300)
    bpm_max: int | None = Field(default=None, ge=30, le=300)
    instrumental: bool = True
    default_track_count: int = Field(default=5, ge=1, le=50)
    storage_folder: str | None = None

    @field_validator("bpm_max")
    @classmethod
    def validate_bpm(cls, value: int | None, info):
        minimum = info.data.get("bpm_min")
        if value is not None and minimum is not None and value < minimum:
            raise ValueError("bpm_max must be greater than or equal to bpm_min")
        return value


class ArtistCreate(ArtistBase):
    pass


class ArtistUpdate(ArtistBase):
    pass


class ArtistOut(ArtistBase):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    storage_folder: str
    created_at: datetime
    updated_at: datetime


class GenerateRequest(BaseModel):
    count: int = Field(ge=1, le=50)


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    artist_id: UUID
    artist_name: str
    status: str
    requested_tracks: int
    completed_tracks: int
    error_message: str | None
    screenshot_path: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class TrackOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    artist_id: UUID
    artist_name: str
    job_id: UUID | None
    title: str
    file_name: str
    file_size: int
    created_at: datetime


class BrowserStateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    status: str
    message: str
    screenshot_path: str | None
    updated_at: datetime
