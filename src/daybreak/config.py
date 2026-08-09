"""Central configuration for Daybreak, loaded from environment variables / .env.

Every integration reads its settings from here rather than touching os.environ
directly, so new integrations (a new calendar provider, a nutrition API, etc.)
plug in by adding fields here and a corresponding client — nothing else needs
to change.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- Core ---
    anthropic_api_key: str = Field(default="", alias="ANTHROPIC_API_KEY")
    anthropic_model: str = Field(default="claude-sonnet-5", alias="ANTHROPIC_MODEL")
    daybreak_tz: str = Field(default="America/Los_Angeles", alias="DAYBREAK_TZ")
    briefing_time: str = Field(default="05:45", alias="DAYBREAK_BRIEFING_TIME")
    mock_mode: bool = Field(default=False, alias="DAYBREAK_MOCK")

    # --- Oura ---
    oura_token: str = Field(default="", alias="OURA_PERSONAL_ACCESS_TOKEN")
    oura_api_base: str = Field(default="https://api.ouraring.com/v2", alias="OURA_API_BASE")

    # --- Calendar ---
    calendar_provider: Literal["apple", "google"] = Field(
        default="apple", alias="DAYBREAK_CALENDAR_PROVIDER"
    )
    apple_icloud_id: str = Field(default="", alias="APPLE_ICLOUD_ID")
    apple_icloud_app_password: str = Field(default="", alias="APPLE_ICLOUD_APP_PASSWORD")
    apple_icloud_caldav_url: str = Field(
        default="https://caldav.icloud.com", alias="APPLE_ICLOUD_CALDAV_URL"
    )
    google_oauth_client_secrets_file: str = Field(
        default="./secrets/google_client_secret.json", alias="GOOGLE_OAUTH_CLIENT_SECRETS_FILE"
    )
    google_oauth_token_file: str = Field(
        default="./secrets/google_token.json", alias="GOOGLE_OAUTH_TOKEN_FILE"
    )

    # --- Storage ---
    db_path: str = Field(default="./data/daybreak.sqlite3", alias="DAYBREAK_DB_PATH")

    @property
    def db_file(self) -> Path:
        path = Path(self.db_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        return path


@lru_cache
def get_settings() -> Settings:
    return Settings()
