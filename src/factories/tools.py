"""Factory for creating Strava tools."""

from logging import getLogger
from langchain.tools import tool, BaseTool

from stravalib.client import Client
from models.tools import AthleteProfile, Activity, ActivityDetail
from services.strava_service import StravaService

logger = getLogger(__name__)


def create_strava_tools(client: Client) -> list[BaseTool]:
    """Creates tool instances bound to a Strava client.

    Args:
        client: The Strava client instance

    Returns:
        list[BaseTool]: List of tool instances
    """

    strava_service = StravaService(client=client)

    @tool
    def get_athlete_profile() -> AthleteProfile:
        """
        Fetches the athlete's profile information from Strava.

        Returns:
            AthleteProfile: Athlete profile details.
        """
        return strava_service.get_athlete_profile()

    # NOTE: Consider doing some arithmetic on the acquired activities to return more insightful metrics (e.g. total distance, average pace, etc.)
    # to reduce agent reasoning load and improve response quality. Doing this may remove
    # the need for the additional metrics tools.
    # TODO: Add unit support (km vs mi).
    @tool
    def get_activities(
        before: str | None = None,
        after: str | None = None,
        limit: int | None = None,
    ) -> list[Activity]:
        """Fetches the athlete's activities from Strava.

        Args:
            before (str | None): ISO 8601 formatted date string to filter activities before this date.
            after (str | None): ISO 8601 formatted date string to filter activities after this date.
            limit (int | None): Maximum number of activities to fetch.

        Returns:
            list[Activity]: A list of activity objects.
        """
        return strava_service.get_activities(before=before, after=after, limit=limit)

    # TODO: Add unit support (km vs mi).
    @tool
    def get_activity_details(
        activity_id: int, include_all_efforts: bool = False
    ) -> ActivityDetail:
        """Fetches detailed information about a specific activity.

        Args:
            activity_id (int): The ID of the activity to fetch details for.
            include_all_efforts (bool): Whether to include all efforts in the response.

        Returns:
            ActivityDetail: Detailed activity information.
        """
        return strava_service.get_activity_details(
            activity_id=activity_id,
            include_all_efforts=include_all_efforts,
        )

    return [get_athlete_profile, get_activities, get_activity_details]
