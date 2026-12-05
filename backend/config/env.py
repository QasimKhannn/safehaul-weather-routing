"""Typed environment settings. Importing this module fails fast if required vars are missing."""

from pathlib import Path
from typing import Annotated

from django.core.exceptions import ImproperlyConfigured
from pydantic import Field, ValidationError, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_ENV_FILE = BACKEND_DIR / ".env"


class Env(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", frozen=True)

    django_secret_key: str = Field(min_length=1, repr=False)
    django_debug: bool = False
    django_allowed_hosts: Annotated[list[str], NoDecode] = Field(default_factory=list)
    here_api_key: str = Field(min_length=1, repr=False)
    # Optional: unset means the SQLite database cache (docs/plan.md section 3).
    redis_url: str | None = Field(default=None, repr=False)
    cors_allowed_origins: Annotated[list[str], NoDecode] = Field(default_factory=list)
    # Open-Meteo's free tier limits requests per IP, and hosts with shared outbound IPs
    # (Render's free tier) exhaust the daily limit. Production points this at the
    # frontend's forwarding function (frontend/api/forecast.ts); locally it calls Open-Meteo.
    open_meteo_url: str = "https://api.open-meteo.com/v1/forecast"

    @field_validator("redis_url", mode="before")
    @classmethod
    def blank_is_unset(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("django_allowed_hosts", "cors_allowed_origins", mode="before")
    @classmethod
    def split_comma_list(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value


def load_env(env_file: Path | None = DEFAULT_ENV_FILE) -> Env:
    """Read settings from the process environment, then `env_file` if it exists."""
    try:
        return Env(_env_file=env_file)
    except ValidationError as exc:
        names = sorted({str(error["loc"][0]).upper() for error in exc.errors()})
        # `from None`: pydantic's error text includes the raw values, which may be secrets.
        raise ImproperlyConfigured(
            f"Missing or invalid environment variables: {', '.join(names)}. "
            "See backend/.env.example."
        ) from None


env = load_env()
