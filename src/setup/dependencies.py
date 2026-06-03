"""Setup module for dependency injection and service initialization."""

from logging import getLogger
from typing import Optional

from services.coaching_agent_service import CoachingAgentService
from services.google_sheets_service import GoogleSheetsService
from services.session_service import SessionService
from setup.settings import Settings, get_settings

logger = getLogger(__name__)

# Singleton instances
_coaching_agent_service: Optional[CoachingAgentService] = None
_session_service: Optional[SessionService] = None
_google_sheets_service: Optional[GoogleSheetsService] = None
_settings: Optional[Settings] = None


def init_services():
    """Initialize all services."""
    global _coaching_agent_service, _session_service, _google_sheets_service, _settings

    try:
        logger.info("Initializing services...")
        _settings = get_settings()
        _session_service = SessionService()
        _coaching_agent_service = CoachingAgentService(
            session_service=_session_service,
            settings=_settings,
        )
        _google_sheets_service = GoogleSheetsService(settings=_settings)
        _google_sheets_service.start_scheduler()
        logger.info("Services initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize services: {e}")
        raise


def shutdown_services():
    """Shutdown all services gracefully."""
    global _google_sheets_service

    try:
        if _google_sheets_service is not None:
            _google_sheets_service.stop_scheduler()
    except Exception as e:
        logger.error(f"Failed to shutdown services cleanly: {e}")


def get_coaching_agent_service() -> CoachingAgentService:
    """
    Get the CoachingAgentService instance (FastAPI dependency).

    Returns:
        CoachingAgentService: The service instance

    Raises:
        RuntimeError: If services not initialized
    """
    if _coaching_agent_service is None:
        raise RuntimeError("Services not initialized. Call init_services() first.")
    return _coaching_agent_service


def get_session_service() -> SessionService:
    """
    Get the SessionService instance (FastAPI dependency).

    Returns:
        SessionService: The service instance

    Raises:
        RuntimeError: If services not initialized
    """
    if _session_service is None:
        raise RuntimeError("Services not initialized. Call init_services() first.")
    return _session_service


def get_google_sheets_service() -> GoogleSheetsService:
    """
    Get the GoogleSheetsService instance (FastAPI dependency).

    Returns:
        GoogleSheetsService: The service instance

    Raises:
        RuntimeError: If services not initialized
    """
    if _google_sheets_service is None:
        raise RuntimeError("Services not initialized. Call init_services() first.")
    return _google_sheets_service


def get_app_settings() -> Settings:
    """Get the shared Settings instance.

    Returns:
        Settings: The application settings instance.
    """
    return get_settings()
