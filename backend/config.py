from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "CityConnect AI"
    app_env: str = "development"
    secret_key: str = os.environ.get("SECRET_KEY", "dev-only-ephemeral-secret-change-in-production")
    access_token_expire_minutes: int = 720
    database_url: str = f"sqlite:///{(BASE_DIR / 'database' / 'cityconnect.db').as_posix()}"
    allowed_origins: str = "http://127.0.0.1:8000,http://localhost:8000"

    gemini_api_key: str = ""
    gemini_model: str = "gemini-4-hydrogen"

    google_maps_server_api_key: str = ""
    google_maps_browser_key: str = ""

    default_city_name: str = "Bengaluru"
    default_center_lat: float = 12.9716
    default_center_lng: float = 77.5946

    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_from_number: str = ""
    expo_push_access_token: str = ""

    upload_dir: Path = BASE_DIR / "uploads"
    max_upload_bytes: int = 5 * 1024 * 1024

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
