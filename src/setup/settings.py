"""Centralized application settings loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache
from json import loads as json_loads

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class GoogleSheetsSyncTarget(BaseModel):
    """Configuration for syncing one athlete to one spreadsheet target."""

    athlete_id: str = Field(default="", description="Expected Strava athlete ID")
    strava_refresh_token: str = Field(
        default="", description="Strava refresh token for this athlete"
    )
    spreadsheet_id: str = Field(default="", description="Target spreadsheet ID")
    range_name: str = Field(default="Sheet1!A:G", description="A1 range for appends")
    enabled: bool = Field(default=True, description="Whether sync is enabled")
    last_synced_activity_id: int | None = Field(
        default=None,
        description="Most recent synced Strava activity ID for dedupe",
    )


class Settings(BaseSettings):
    """Application settings loaded from `.env` and process environment.

    Environment variables map directly to these field names.
    """

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    strava_client_id: int = 0
    strava_client_secret: str = ""
    my_refresh_token: str = ""
    strava_athlete_id: str = ""

    google_sheets_spreadsheet_id: str = ""
    google_sheets_range: str = "Sheet1!A:G"
    google_service_account_file: str = ""
    google_service_account_json: str = ""
    google_sheets_sync_targets_json: str = ""
    google_sheets_sync_database_url: str = ""

    def get_google_sheets_sync_targets(self) -> list[GoogleSheetsSyncTarget]:
        """Return configured Google Sheets sync targets.

        Returns:
            list[GoogleSheetsSyncTarget]: Multi-athlete targets from JSON or legacy env.
        """
        raw_json = self.google_sheets_sync_targets_json.strip()
        if raw_json:
            payload = json_loads(raw_json)
            if not isinstance(payload, list):
                raise ValueError("GOOGLE_SHEETS_SYNC_TARGETS_JSON must be a JSON array")

            return [
                GoogleSheetsSyncTarget(
                    athlete_id=str(item.get("athlete_id", "")).strip(),
                    strava_refresh_token=str(
                        item.get("strava_refresh_token", "")
                    ).strip(),
                    spreadsheet_id=str(item.get("spreadsheet_id", "")).strip(),
                    range_name=str(
                        item.get("range_name", self.google_sheets_range)
                    ).strip()
                    or self.google_sheets_range,
                    enabled=bool(item.get("enabled", True)),
                    last_synced_activity_id=(
                        int(item["last_synced_activity_id"])
                        if item.get("last_synced_activity_id") is not None
                        else None
                    ),
                )
                for item in payload
                if isinstance(item, dict)
            ]

        # Backward-compatible single-athlete fallback.
        return [
            GoogleSheetsSyncTarget(
                athlete_id=self.strava_athlete_id.strip(),
                strava_refresh_token=self.my_refresh_token.strip(),
                spreadsheet_id=self.google_sheets_spreadsheet_id.strip(),
                range_name=self.google_sheets_range.strip() or "Sheet1!A:G",
                enabled=True,
            )
        ]


@lru_cache
def get_settings() -> Settings:
    """Return a cached settings instance.

    Returns:
        Settings: Application settings loaded from environment values.
    """
    return Settings()
