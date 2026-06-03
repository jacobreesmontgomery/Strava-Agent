"""Service for deterministic Strava to Google Sheets synchronization."""

from __future__ import annotations

from json import loads as json_loads
from datetime import datetime, timedelta
from logging import getLogger
from threading import Lock
from typing import Any, cast
from zoneinfo import ZoneInfo

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from google.oauth2 import service_account
from googleapiclient.discovery import Resource, build

from stravalib.client import Client
from stravalib.protocol import AccessInfo

from models.tools import Activity
from repositories.google_sheets_sync_repository import GoogleSheetsSyncRepository
from services.strava_service import StravaService
from setup.settings import GoogleSheetsSyncTarget, Settings, get_settings

logger = getLogger(__name__)


class GoogleSheetsService:
    """Synchronize the latest Strava activity into a Google Sheets row."""

    SHEETS_SCOPE = ["https://www.googleapis.com/auth/spreadsheets"]

    def __init__(self, settings: Settings | None = None):
        """Initialize scheduler and integration configuration.

        Args:
            settings: Optional injected application settings.
        """
        self.settings = settings or get_settings()
        self.strava_client_id = self.settings.strava_client_id
        self.strava_client_secret = self.settings.strava_client_secret
        self.service_account_file = self.settings.google_service_account_file.strip()
        self.service_account_json = self.settings.google_service_account_json.strip()
        self._sync_targets = self.settings.get_google_sheets_sync_targets()
        self._sync_repository: GoogleSheetsSyncRepository | None = None
        database_url = self.settings.google_sheets_sync_database_url.strip()
        if database_url:
            repository = GoogleSheetsSyncRepository(database_url=database_url)
            repository.init_schema()
            if not repository.has_targets() and self._sync_targets:
                repository.seed_targets(targets=self._sync_targets)
                logger.info(
                    "Seeded Google Sheets sync targets into Postgres from environment"
                )
            self._sync_repository = repository
        self._athlete_statuses: dict[str, dict[str, str | int | float | bool]] = {}

        self._scheduler: BackgroundScheduler | None = None
        self._sync_lock = Lock()
        self._eastern_tz = ZoneInfo("America/New_York")

    def start_scheduler(self) -> None:
        """Start the daily deterministic sync at 9:00 PM ET.

        Returns:
            None
        """
        if self._scheduler and self._scheduler.running:
            return

        scheduler = BackgroundScheduler(timezone=self._eastern_tz)
        scheduler.add_job(
            self.run_daily_sync,
            trigger=CronTrigger(hour=21, minute=0, timezone=self._eastern_tz),
            id="strava_to_google_sheets_daily_sync",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
            misfire_grace_time=900,
        )
        scheduler.start()
        self._scheduler = scheduler
        logger.info("Google Sheets deterministic sync scheduler started (9:00 PM ET)")

    def stop_scheduler(self) -> None:
        """Stop scheduler gracefully during application shutdown.

        Returns:
            None
        """
        scheduler = self._scheduler
        if scheduler and scheduler.running:
            scheduler.shutdown(wait=False)
            logger.info("Google Sheets scheduler stopped")

    def scheduler_status(self) -> dict[str, str | bool]:
        """Return scheduler state and timing metadata.

        Returns:
            dict[str, str | bool]: Scheduler run state and next execution time.
        """
        scheduler = self._scheduler
        if not scheduler:
            return {
                "running": False,
                "job_id": "strava_to_google_sheets_daily_sync",
                "timezone": "America/New_York",
                "next_run_time": "",
            }

        job = scheduler.get_job("strava_to_google_sheets_daily_sync")
        next_run_time = (
            job.next_run_time.isoformat() if job and job.next_run_time else ""
        )

        return {
            "running": bool(scheduler.running),
            "job_id": "strava_to_google_sheets_daily_sync",
            "timezone": "America/New_York",
            "next_run_time": next_run_time,
        }

    def run_daily_sync(self) -> dict[str, Any]:
        """Fetch latest activity and append one deterministic row per enabled athlete.

        Returns:
            dict[str, Any]: Batch summary and per-athlete results.

        Raises:
            Exception: Re-raises failures from Strava or Google API calls.
        """
        with self._sync_lock:
            self._validate_required_config()
            sheets_service = self._build_sheets_service()

            targets = self._load_sync_targets()
            enabled_targets = [target for target in targets if target.enabled]
            results: list[dict[str, Any]] = []

            for target in enabled_targets:
                athlete_key = target.athlete_id or "unknown-athlete"
                try:
                    result = self._run_sync_for_target(
                        target=target,
                        sheets_service=sheets_service,
                    )
                    results.append(result)
                except Exception as e:
                    logger.error(
                        "Failed to sync athlete %s to Google Sheets: %s",
                        athlete_key,
                        e,
                    )
                    if self._sync_repository:
                        self._sync_repository.mark_sync_error(
                            athlete_id=athlete_key,
                            error=str(e),
                        )
                    self._athlete_statuses[athlete_key] = {
                        "athlete_id": athlete_key,
                        "status": "error",
                        "last_run_at": datetime.now(self._eastern_tz).isoformat(),
                        "last_error": str(e),
                    }
                    results.append(
                        {
                            "athlete_id": athlete_key,
                            "status": "error",
                            "error": str(e),
                        }
                    )

            success_count = len(
                [result for result in results if result["status"] == "success"]
            )
            skipped_count = len(
                [result for result in results if result["status"] == "skipped"]
            )
            error_count = len(results) - success_count - skipped_count
            overall_status = "success" if error_count == 0 else "partial_success"

            return {
                "status": overall_status,
                "synced_athletes": success_count,
                "skipped_athletes": skipped_count,
                "failed_athletes": error_count,
                "total_targets": len(enabled_targets),
                "results": results,
            }

    def run_sync_for_athlete(self, athlete_id: str) -> dict[str, Any]:
        """Run sync for one configured athlete.

        Args:
            athlete_id: Expected Strava athlete ID.

        Returns:
            dict[str, Any]: Sync result payload for the athlete.

        Raises:
            ValueError: If athlete target configuration is not found.
        """
        with self._sync_lock:
            self._validate_required_config()
            if self._sync_repository:
                target = self._sync_repository.get_target(athlete_id=athlete_id)
            else:
                target = next(
                    (
                        item
                        for item in self._sync_targets
                        if item.enabled and item.athlete_id == athlete_id
                    ),
                    None,
                )

            if target is None:
                raise ValueError(
                    f"No enabled sync target found for athlete_id={athlete_id}"
                )
            if not target.enabled:
                raise ValueError(f"Sync target for athlete_id={athlete_id} is disabled")

            sheets_service = self._build_sheets_service()
            return self._run_sync_for_target(
                target=target, sheets_service=sheets_service
            )

    def _validate_required_config(self) -> None:
        """Validate required environment configuration.

        Returns:
            None

        Raises:
            ValueError: If any required value is missing.
        """
        missing = []
        if not self.strava_client_id:
            missing.append("STRAVA_CLIENT_ID")
        if not self.strava_client_secret:
            missing.append("STRAVA_CLIENT_SECRET")
        if not (self.service_account_file or self.service_account_json):
            missing.append("GOOGLE_SERVICE_ACCOUNT_FILE or GOOGLE_SERVICE_ACCOUNT_JSON")
        if not self._load_sync_targets():
            missing.append(
                "google_sheets_sync_targets.json file or legacy single-athlete values"
            )

        if missing:
            raise ValueError(
                f"Missing required environment values: {', '.join(missing)}"
            )

    def _refresh_access_token(self, refresh_token: str) -> AccessInfo:
        """Refresh Strava OAuth token using the configured refresh token.

        Args:
            refresh_token: Strava refresh token for the target athlete.

        Returns:
            AccessInfo: Refreshed Strava access and refresh token payload.
        """
        client = Client()
        response: AccessInfo = client.refresh_access_token(
            client_id=self.strava_client_id,
            client_secret=self.strava_client_secret,
            refresh_token=refresh_token,
        )
        return response

    def _build_strava_client(self, refresh_token: str) -> tuple[Client, AccessInfo]:
        """Build an authenticated Strava client.

        Args:
            refresh_token: Strava refresh token for the target athlete.

        Returns:
            tuple[Client, AccessInfo]: Authenticated client and refreshed auth payload.
        """
        auth_data = self._refresh_access_token(refresh_token=refresh_token)
        client = Client(
            access_token=auth_data["access_token"],
            refresh_token=auth_data["refresh_token"],
            token_expires=auth_data["expires_at"],
        )
        return client, auth_data

    def _run_sync_for_target(
        self,
        target: GoogleSheetsSyncTarget,
        sheets_service: Resource,
    ) -> dict[str, Any]:
        """Execute one athlete-to-sheet synchronization.

        Args:
            target: Athlete-specific sync target configuration.
            sheets_service: Authenticated Google Sheets API resource.

        Returns:
            dict[str, Any]: Sync summary for the athlete.
        """
        self._validate_target_config(target=target)
        athlete_key = target.athlete_id or "unknown-athlete"

        strava_client, auth_data = self._build_strava_client(
            refresh_token=target.strava_refresh_token
        )
        strava_service = StravaService(client=strava_client)

        rotated_refresh_token = str(auth_data.get("refresh_token", "")).strip()
        if (
            self._sync_repository
            and rotated_refresh_token
            and rotated_refresh_token != target.strava_refresh_token
        ):
            self._sync_repository.update_refresh_token(
                athlete_id=athlete_key,
                refresh_token=rotated_refresh_token,
            )
            target.strava_refresh_token = rotated_refresh_token

        activity = self._get_latest_activity(
            strava_service=strava_service,
            expected_athlete_id=target.athlete_id,
        )
        latest_activity_id = int(activity.id) if activity else None

        if (
            latest_activity_id is not None
            and target.last_synced_activity_id is not None
            and latest_activity_id == target.last_synced_activity_id
        ):
            if self._sync_repository:
                self._sync_repository.mark_sync_skipped(
                    athlete_id=athlete_key,
                    last_synced_activity_id=latest_activity_id,
                )
            skipped_result = {
                "athlete_id": athlete_key,
                "status": "skipped",
                "reason": "latest_activity_already_synced",
                "activity_id": latest_activity_id,
            }
            self._athlete_statuses[athlete_key] = {
                "athlete_id": athlete_key,
                "status": "skipped",
                "last_run_at": datetime.now(self._eastern_tz).isoformat(),
                "updated_rows": 0,
                "updated_cells": 0,
                "last_error": "",
            }
            return skipped_result

        row = self._build_row(activity=activity)

        sheets_api = cast(Any, sheets_service)
        result = (
            sheets_api.spreadsheets()
            .values()
            .append(
                spreadsheetId=target.spreadsheet_id,
                range=target.range_name,
                valueInputOption="USER_ENTERED",
                insertDataOption="INSERT_ROWS",
                body={"values": [row]},
            )
            .execute()
        )

        updates = result.get("updates", {})
        sync_result = {
            "athlete_id": athlete_key,
            "status": "success",
            "updated_rows": int(updates.get("updatedRows", 0)),
            "updated_cells": int(updates.get("updatedCells", 0)),
            "activity_id": latest_activity_id,
            "week_of": str(row[0]),
            "description": str(row[6]),
            "distance_mi": float(row[3]) if row[3] else 0.0,
            "pace_min_per_mi": str(row[5]),
        }

        if self._sync_repository:
            self._sync_repository.mark_sync_success(
                athlete_id=athlete_key,
                updated_rows=int(updates.get("updatedRows", 0)),
                updated_cells=int(updates.get("updatedCells", 0)),
                last_synced_activity_id=latest_activity_id,
            )

        self._athlete_statuses[athlete_key] = {
            "athlete_id": athlete_key,
            "status": "success",
            "last_run_at": datetime.now(self._eastern_tz).isoformat(),
            "updated_rows": int(updates.get("updatedRows", 0)),
            "updated_cells": int(updates.get("updatedCells", 0)),
            "last_error": "",
        }

        logger.info(
            "Synced athlete %s to Google Sheets: rows=%s cells=%s",
            athlete_key,
            updates.get("updatedRows", 0),
            updates.get("updatedCells", 0),
        )
        return sync_result

    @staticmethod
    def _validate_target_config(target: GoogleSheetsSyncTarget) -> None:
        """Validate one athlete sync target.

        Args:
            target: Athlete-specific sync target.

        Returns:
            None

        Raises:
            ValueError: If required fields are missing.
        """
        missing = []
        if not target.athlete_id:
            missing.append("athlete_id")
        if not target.strava_refresh_token:
            missing.append("strava_refresh_token")
        if not target.spreadsheet_id:
            missing.append("spreadsheet_id")
        if not target.range_name:
            missing.append("range_name")

        if missing:
            raise ValueError(
                "Invalid Google Sheets sync target. Missing: " + ", ".join(missing)
            )

    def _build_sheets_service(self) -> Resource:
        """Build authenticated Google Sheets API resource.

        Returns:
            Resource: Google Sheets API resource client.
        """
        if self.service_account_file:
            credentials = service_account.Credentials.from_service_account_file(
                self.service_account_file,
                scopes=self.SHEETS_SCOPE,
            )
        else:
            credentials = service_account.Credentials.from_service_account_info(
                json_loads(self.service_account_json),
                scopes=self.SHEETS_SCOPE,
            )

        return build("sheets", "v4", credentials=credentials, cache_discovery=False)

    def _get_latest_activity(
        self,
        strava_service: StravaService,
        expected_athlete_id: str,
    ) -> Activity | None:
        """Fetch latest summary activity and validate athlete identity.

        Args:
            strava_service: Service instance used for Strava access.

        Returns:
            Activity | None: Latest activity summary, if one exists.

        Raises:
            ValueError: If authenticated athlete does not match configured athlete ID.
        """
        athlete_profile = strava_service.get_athlete_profile()

        if expected_athlete_id and str(athlete_profile.id) != expected_athlete_id:
            raise ValueError(
                "Authenticated Strava athlete does not match STRAVA_ATHLETE_ID"
            )

        activities = strava_service.get_activities(limit=1)
        return activities[0] if activities else None

    def athlete_sync_statuses(self) -> list[dict[str, str | int | float | bool]]:
        """Return per-athlete sync status and configuration summary.

        Returns:
            list[dict[str, str | int | float | bool]]: One entry per configured athlete.
        """
        if self._sync_repository:
            return self._sync_repository.get_status_rows()

        statuses: list[dict[str, str | int | float | bool]] = []
        for target in self._sync_targets:
            athlete_key = target.athlete_id or "unknown-athlete"
            status = self._athlete_statuses.get(
                athlete_key,
                {
                    "athlete_id": athlete_key,
                    "status": "not_run",
                    "last_run_at": "",
                    "updated_rows": 0,
                    "updated_cells": 0,
                    "last_error": "",
                },
            )
            statuses.append(
                {
                    "athlete_id": athlete_key,
                    "enabled": bool(target.enabled),
                    "spreadsheet_id": target.spreadsheet_id,
                    "range_name": target.range_name,
                    **status,
                }
            )
        return statuses

    def _load_sync_targets(self) -> list[GoogleSheetsSyncTarget]:
        """Load sync targets from persistence when configured, otherwise env.

        Returns:
            list[GoogleSheetsSyncTarget]: Configured sync targets.
        """
        if self._sync_repository:
            targets = self._sync_repository.get_targets(enabled_only=False)
            self._sync_targets = targets
            return targets
        return self._sync_targets

    def _build_row(self, activity: Activity | None) -> list[str | float]:
        """Build one Google Sheets row for the provided activity.

        Args:
            activity: Latest activity summary or None when no activities exist.

        Returns:
            list[str | float]: Row values matching configured sheet columns.
        """
        now_et = datetime.now(self._eastern_tz)
        week_of = (now_et - timedelta(days=now_et.weekday())).strftime("%m/%d/%Y")
        date_str = now_et.strftime("%m/%d/%Y")
        time_est_str = now_et.strftime("%I:%M:%S %p EST")

        if not activity:
            return [week_of, date_str, time_est_str, "", "", "", "No activity found"]

        start_dt = self._coerce_datetime(value=activity.start_date)
        start_dt_et = start_dt.astimezone(self._eastern_tz)

        distance_m = self._to_float(activity.distance)
        moving_seconds = self._to_seconds(activity.moving_time)

        distance_mi = round(distance_m / 1609.34, 2) if distance_m > 0 else 0.0
        time_str = self._format_hh_mm_ss(total_seconds=moving_seconds)
        pace_str = self._format_pace_min_mi(
            moving_seconds=moving_seconds,
            distance_miles=distance_m / 1609.34 if distance_m > 0 else 0,
        )
        description = activity.name or "Strava activity"
        week_of = (start_dt_et - timedelta(days=start_dt_et.weekday())).strftime(
            "%m/%d/%Y"
        )

        return [
            week_of,
            start_dt_et.strftime("%m/%d/%Y"),
            start_dt_et.strftime("%I:%M:%S %p EST"),
            distance_mi,
            time_str,
            pace_str,
            description,
        ]

    @staticmethod
    def _to_float(value: object) -> float:
        """Convert numeric-like values to float.

        Args:
            value: Value to convert.

        Returns:
            float: Converted float value or 0.0 on failure.
        """
        try:
            return (
                float(value)
                if isinstance(value, (int, float, str))
                else float(cast(Any, value))
            )
        except (TypeError, ValueError):
            return 0.0

    @staticmethod
    def _to_seconds(value: object) -> int:
        """Convert duration-like values to integer seconds.

        Args:
            value: Duration value or seconds-like scalar.

        Returns:
            int: Converted integer seconds or 0 on failure.
        """
        if isinstance(value, timedelta):
            return int(value.total_seconds())
        try:
            return (
                int(value)
                if isinstance(value, (int, float, str))
                else int(cast(Any, value))
            )
        except (TypeError, ValueError):
            return 0

    @staticmethod
    def _coerce_datetime(value: object) -> datetime:
        """Normalize datetime values to timezone-aware objects.

        Args:
            value: Candidate datetime object.

        Returns:
            datetime: Timezone-aware datetime in UTC fallback when unavailable.
        """
        if isinstance(value, datetime):
            return value if value.tzinfo else value.replace(tzinfo=ZoneInfo("UTC"))
        return datetime.now(ZoneInfo("UTC"))

    @staticmethod
    def _format_hh_mm_ss(total_seconds: int) -> str:
        """Format seconds into HH:MM:SS.

        Args:
            total_seconds: Duration in seconds.

        Returns:
            str: HH:MM:SS formatted duration.
        """
        hours = total_seconds // 3600
        minutes = (total_seconds % 3600) // 60
        seconds = total_seconds % 60
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"

    @staticmethod
    def _format_pace_min_mi(moving_seconds: int, distance_miles: float) -> str:
        """Format pace as minutes per mile.

        Args:
            moving_seconds: Moving time duration in seconds.
            distance_miles: Distance in miles.

        Returns:
            str: Pace in M:SS format, or empty string for invalid distance.
        """
        if distance_miles <= 0:
            return ""
        pace_seconds = int(round(moving_seconds / distance_miles))
        minutes = pace_seconds // 60
        seconds = pace_seconds % 60
        return f"{minutes}:{seconds:02d}"
