from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://sunostreamer:sunostreamer@postgres:5432/sunostreamer"
    redis_url: str = "redis://redis:6379/0"
    queue_key: str = "sunostreamer:generation_jobs"
    data_root: Path = Path("/data")
    admin_email: str = "owner@example.com"
    admin_password: str = "change-me-now"
    jwt_secret: str = "development-secret-change-me"
    jwt_ttl_hours: int = 24
    cookie_secure: bool = True
    suno_automation_mode: str = "mock"
    suno_base_url: str = "https://suno.com"
    suno_generation_timeout_seconds: int = 1200
    browser_headless: bool = False
    browser_login_only: bool = False
    browser_profile_dir: Path = Path("/data/chromium-profile")
    browser_download_dir: Path = Path("/data/downloads")
    screenshot_dir: Path = Path("/data/screenshots")


@lru_cache
def get_settings() -> Settings:
    return Settings()
