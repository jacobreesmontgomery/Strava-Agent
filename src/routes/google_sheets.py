"""Routes for deterministic Strava to Google Sheets synchronization."""

from logging import getLogger
from fastapi import APIRouter, Depends, HTTPException, status

from services.google_sheets_service import GoogleSheetsService
from setup.dependencies import get_google_sheets_service

logger = getLogger(__name__)

router = APIRouter(prefix="/api/google-sheets", tags=["google-sheets"])


@router.post("/sync")
async def run_google_sheets_sync(
    google_sheets_service: GoogleSheetsService = Depends(get_google_sheets_service),
) -> dict:
    """Manually trigger deterministic sync runs for all enabled athletes."""
    try:
        result = google_sheets_service.run_daily_sync()
        return result
    except ValueError as e:
        logger.error("Google Sheets sync validation error: %s", e)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )
    except Exception as e:
        logger.error("Google Sheets sync failed: %s", e)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to sync Strava data to Google Sheets",
        )


@router.post("/sync/{athlete_id}")
async def run_google_sheets_sync_for_athlete(
    athlete_id: str,
    google_sheets_service: GoogleSheetsService = Depends(get_google_sheets_service),
) -> dict:
    """Manually trigger deterministic sync for one configured athlete."""
    try:
        return google_sheets_service.run_sync_for_athlete(athlete_id=athlete_id)
    except ValueError as e:
        logger.error("Google Sheets athlete sync validation error: %s", e)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )
    except Exception as e:
        logger.error("Google Sheets athlete sync failed: %s", e)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to sync Strava data to Google Sheets for athlete",
        )


@router.get("/status")
async def google_sheets_scheduler_status(
    google_sheets_service: GoogleSheetsService = Depends(get_google_sheets_service),
) -> dict:
    """Get scheduler status and per-athlete sync metadata."""
    try:
        return {
            **google_sheets_service.scheduler_status(),
            "athletes": google_sheets_service.athlete_sync_statuses(),
        }
    except Exception as e:
        logger.error("Failed to read Google Sheets scheduler status: %s", e)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to read scheduler status",
        )
