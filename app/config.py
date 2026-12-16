from functools import lru_cache
from pathlib import Path
from secrets import token_urlsafe
from typing import Literal

from pydantic import AnyHttpUrl, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    app_env: Literal["development", "production", "test"] = "development"
    demo_mode: bool = True
    database_url: str = f"sqlite:///{ROOT / 'jishnu.sqlite3'}"
    secret_key: str = Field(default_factory=lambda: token_urlsafe(48))
    base_url: AnyHttpUrl = AnyHttpUrl("http://127.0.0.1:8000")
    appointments_enabled: bool = False
    whatsapp_consultations_enabled: bool = True
    indexing_enabled: bool = False
    clinic_media_approved: bool = False
    secure_cookies: bool = False
    allowed_hosts: str = ""
    request_window_days: int = Field(30, ge=1, le=180)
    retention_days: int = Field(90, ge=1, le=3650)
    session_minutes: int = Field(45, ge=5, le=720)
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_to: str = ""
    smtp_implicit_tls: bool = False

    @model_validator(mode="after")
    def production_requirements(self):
        for prefix in ("postgres://", "postgresql://"):
            if self.database_url.startswith(prefix):
                self.database_url = "postgresql+psycopg://" + self.database_url[len(prefix):]
        if self.app_env == "production":
            if self.base_url.scheme != "https" or not self.secure_cookies:
                raise ValueError("Production requires HTTPS and secure cookies")
            if "secret_key" not in self.model_fields_set or len(self.secret_key) < 32 or self.secret_key.startswith("replace-"):
                raise ValueError("Configure a unique production SECRET_KEY with at least 32 characters")
            if not self.database_url.startswith("postgresql+psycopg://"):
                raise ValueError("Production requires PostgreSQL")
        elif not self.secret_key or self.secret_key.startswith("replace-"):
            self.secret_key = token_urlsafe(48)
        return self

    @property
    def origin(self) -> str:
        return str(self.base_url).rstrip("/")

@lru_cache
def get_settings() -> Settings:
    return Settings()
