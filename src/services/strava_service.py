"""Service layer for Strava data retrieval and normalization."""

from __future__ import annotations

from datetime import datetime, timedelta
from logging import getLogger
from typing import Any, cast
from zoneinfo import ZoneInfo

from stravalib.client import Client
from stravalib.model import DetailedActivity, DetailedAthlete

from models.tools import Activity, ActivityDetail, AthleteProfile, Split

logger = getLogger(__name__)


class StravaService:
    """Service for retrieving and shaping Strava API data."""

    def __init__(self, client: Client):
        """Initialize the service with a Strava client.

        Args:
            client: Authenticated Strava client instance.
        """
        self.client = client

    def get_athlete_profile(self) -> AthleteProfile:
        """Fetch the authenticated athlete profile.

        Returns:
            AthleteProfile: Normalized athlete profile details.

        Raises:
            Exception: Propagates client errors from Strava.
        """
        try:
            athlete: DetailedAthlete = self.client.get_athlete()
            profile = AthleteProfile(
                id=athlete.id or 0,
                username=athlete.username or "",
                bio=athlete.description,
                firstname=athlete.firstname or "",
                lastname=athlete.lastname or "",
                city=athlete.city,
                country=athlete.country,
            )
            logger.info("Successfully fetched athlete profile for %s", athlete.username)
            return profile
        except Exception as e:
            logger.error("Error fetching athlete profile: %s", e)
            raise

    def get_activities(
        self,
        before: str | None = None,
        after: str | None = None,
        limit: int | None = None,
    ) -> list[Activity]:
        """Fetch activities for the authenticated athlete.

        Args:
            before: ISO 8601 date filter for activities before this timestamp.
            after: ISO 8601 date filter for activities after this timestamp.
            limit: Maximum number of activities to return.

        Returns:
            list[Activity]: Normalized activity summaries.

        Raises:
            Exception: Propagates client errors from Strava.
        """
        try:
            activities_raw = self.client.get_activities(
                before=before,
                after=after,
                limit=limit,
            )

            activities = [
                Activity(
                    id=activity.id or 0,
                    name=activity.name or "",
                    type=str(activity.type or ""),
                    distance=self._to_float(activity.distance),
                    moving_time=self._to_seconds(activity.moving_time),
                    elapsed_time=self._to_seconds(activity.elapsed_time),
                    start_date=self._coerce_datetime(activity.start_date),
                )
                for activity in activities_raw
            ]

            logger.info(
                "Successfully fetched %s activities (limit: %s)",
                len(activities),
                limit,
            )
            return activities
        except Exception as e:
            logger.error("Error fetching activities: %s", e)
            raise

    def get_activity_details(
        self, activity_id: int, include_all_efforts: bool = False
    ) -> ActivityDetail:
        """Fetch detail-level information for one activity.

        Args:
            activity_id: Strava activity identifier.
            include_all_efforts: Whether to include all efforts in the response.

        Returns:
            ActivityDetail: Normalized detailed activity payload.

        Raises:
            Exception: Propagates client errors from Strava.
        """
        try:
            activity: DetailedActivity = self.client.get_activity(
                activity_id=activity_id,
                include_all_efforts=include_all_efforts,
            )

            splits = []
            if activity.splits_metric:
                splits = [
                    Split(
                        distance=self._to_float(split.distance),
                        elapsed_time=self._to_seconds(split.elapsed_time),
                        moving_time=self._to_seconds(split.moving_time),
                        pace_zone=split.pace_zone,
                        elevation_difference=self._optional_float(
                            split.elevation_difference
                        ),
                        average_heartrate=self._optional_float(split.average_heartrate),
                        average_speed=self._optional_float(split.average_speed),
                        average_grade_adjusted_speed=self._optional_float(
                            split.average_grade_adjusted_speed
                        ),
                    )
                    for split in activity.splits_metric
                ]

            activity_detail = ActivityDetail(
                id=activity.id or 0,
                name=activity.name or "",
                type=str(activity.type or ""),
                description=activity.description,
                distance=self._to_float(activity.distance),
                moving_time=self._to_seconds(activity.moving_time),
                elapsed_time=self._to_seconds(activity.elapsed_time),
                start_date=self._coerce_datetime(activity.start_date),
                average_speed_m_s=self._optional_float(activity.average_speed),
                max_speed_m_s=self._optional_float(activity.max_speed),
                splits=splits,
            )

            logger.info("Successfully fetched details for activity %s", activity_id)
            return activity_detail
        except Exception as e:
            logger.error("Error fetching activity details for %s: %s", activity_id, e)
            raise

    @staticmethod
    def _to_float(value: object) -> float:
        """Convert value to float, defaulting to 0.0.

        Args:
            value: Input value that may represent a float.

        Returns:
            float: Converted numeric value.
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
    def _optional_float(value: object) -> float | None:
        """Convert value to float when present.

        Args:
            value: Input value that may represent a float.

        Returns:
            float | None: Converted numeric value or None when unavailable.
        """
        if value is None:
            return None
        return StravaService._to_float(value)

    @staticmethod
    def _to_seconds(value: object) -> int:
        """Convert value to integer seconds.

        Args:
            value: Input value that may represent seconds or a timedelta.

        Returns:
            int: Converted duration in seconds.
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
        """Normalize datetime values to timezone-aware UTC timestamps.

        Args:
            value: Input value that may be a datetime.

        Returns:
            datetime: Timezone-aware datetime value.
        """
        if isinstance(value, datetime):
            return value if value.tzinfo else value.replace(tzinfo=ZoneInfo("UTC"))
        return datetime.now(ZoneInfo("UTC"))
