"""Postgres persistence for Google Sheets sync targets and sync state."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from psycopg import connect

from setup.settings import GoogleSheetsSyncTarget


class GoogleSheetsSyncRepository:
    """Repository for athlete sync target configuration and status metadata."""

    def __init__(self, database_url: str):
        """Initialize repository.

        Args:
            database_url: Postgres connection string.
        """
        self.database_url = database_url

    def init_schema(self) -> None:
        """Create schema objects required for sync persistence."""
        with connect(self.database_url, autocommit=True) as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS google_sheets_sync_targets (
                        athlete_id TEXT PRIMARY KEY,
                        strava_refresh_token TEXT NOT NULL,
                        spreadsheet_id TEXT NOT NULL,
                        range_name TEXT NOT NULL,
                        enabled BOOLEAN NOT NULL DEFAULT TRUE,
                        last_synced_activity_id BIGINT NULL,
                        last_run_at TIMESTAMPTZ NULL,
                        last_status TEXT NOT NULL DEFAULT 'not_run',
                        last_error TEXT NOT NULL DEFAULT '',
                        updated_rows INTEGER NOT NULL DEFAULT 0,
                        updated_cells INTEGER NOT NULL DEFAULT 0,
                        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                        updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                    )
                    """)

    def has_targets(self) -> bool:
        """Return whether any sync targets exist in persistence."""
        with connect(self.database_url) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) AS count FROM google_sheets_sync_targets")
                row = cur.fetchone()
            return bool(row and int(row[0]) > 0)

    def seed_targets(self, targets: list[GoogleSheetsSyncTarget]) -> None:
        """Insert sync targets when bootstrapping from environment.

        Args:
            targets: Initial target definitions.
        """
        with connect(self.database_url, autocommit=True) as conn:
            with conn.cursor() as cur:
                for target in targets:
                    cur.execute(
                        """
                        INSERT INTO google_sheets_sync_targets (
                            athlete_id,
                            strava_refresh_token,
                            spreadsheet_id,
                            range_name,
                            enabled,
                            last_synced_activity_id
                        )
                        VALUES (%s, %s, %s, %s, %s, %s)
                        ON CONFLICT (athlete_id) DO NOTHING
                        """,
                        (
                            target.athlete_id,
                            target.strava_refresh_token,
                            target.spreadsheet_id,
                            target.range_name,
                            target.enabled,
                            target.last_synced_activity_id,
                        ),
                    )

    def get_targets(self, enabled_only: bool = False) -> list[GoogleSheetsSyncTarget]:
        """Fetch sync targets from persistence.

        Args:
            enabled_only: Whether to return only enabled targets.

        Returns:
            list[GoogleSheetsSyncTarget]: Persisted targets.
        """
        sql = """
            SELECT athlete_id, strava_refresh_token, spreadsheet_id, range_name, enabled,
                   last_synced_activity_id
            FROM google_sheets_sync_targets
        """
        if enabled_only:
            sql += " WHERE enabled = TRUE"
        sql += " ORDER BY athlete_id"

        with connect(self.database_url) as conn:
            with conn.cursor() as cur:
                cur.execute(sql)
                rows = cur.fetchall()

        return [
            GoogleSheetsSyncTarget(
                athlete_id=str(row[0]),
                strava_refresh_token=str(row[1]),
                spreadsheet_id=str(row[2]),
                range_name=str(row[3]),
                enabled=bool(row[4]),
                last_synced_activity_id=(int(row[5]) if row[5] is not None else None),
            )
            for row in rows
        ]

    def get_target(self, athlete_id: str) -> GoogleSheetsSyncTarget | None:
        """Fetch one athlete target by athlete ID.

        Args:
            athlete_id: Athlete identifier.

        Returns:
            GoogleSheetsSyncTarget | None: Target when present.
        """
        with connect(self.database_url) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT athlete_id, strava_refresh_token, spreadsheet_id, range_name, enabled,
                           last_synced_activity_id
                    FROM google_sheets_sync_targets
                    WHERE athlete_id = %s
                    """,
                    (athlete_id,),
                )
                row = cur.fetchone()

        if not row:
            return None

        return GoogleSheetsSyncTarget(
            athlete_id=str(row[0]),
            strava_refresh_token=str(row[1]),
            spreadsheet_id=str(row[2]),
            range_name=str(row[3]),
            enabled=bool(row[4]),
            last_synced_activity_id=(int(row[5]) if row[5] is not None else None),
        )

    def update_refresh_token(self, athlete_id: str, refresh_token: str) -> None:
        """Persist refreshed Strava token for one athlete.

        Args:
            athlete_id: Athlete identifier.
            refresh_token: New refresh token.
        """
        with connect(self.database_url, autocommit=True) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE google_sheets_sync_targets
                    SET strava_refresh_token = %s,
                        updated_at = NOW()
                    WHERE athlete_id = %s
                    """,
                    (refresh_token, athlete_id),
                )

    def mark_sync_success(
        self,
        athlete_id: str,
        updated_rows: int,
        updated_cells: int,
        last_synced_activity_id: int | None,
    ) -> None:
        """Persist successful sync metadata.

        Args:
            athlete_id: Athlete identifier.
            updated_rows: Number of rows updated.
            updated_cells: Number of cells updated.
            last_synced_activity_id: Last synced activity ID.
        """
        with connect(self.database_url, autocommit=True) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE google_sheets_sync_targets
                    SET last_synced_activity_id = %s,
                        last_run_at = NOW(),
                        last_status = 'success',
                        last_error = '',
                        updated_rows = %s,
                        updated_cells = %s,
                        updated_at = NOW()
                    WHERE athlete_id = %s
                    """,
                    (
                        last_synced_activity_id,
                        updated_rows,
                        updated_cells,
                        athlete_id,
                    ),
                )

    def mark_sync_skipped(self, athlete_id: str, last_synced_activity_id: int) -> None:
        """Persist skipped sync metadata for deduped activity.

        Args:
            athlete_id: Athlete identifier.
            last_synced_activity_id: Existing synced activity ID.
        """
        with connect(self.database_url, autocommit=True) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE google_sheets_sync_targets
                    SET last_synced_activity_id = %s,
                        last_run_at = NOW(),
                        last_status = 'skipped',
                        last_error = '',
                        updated_at = NOW()
                    WHERE athlete_id = %s
                    """,
                    (last_synced_activity_id, athlete_id),
                )

    def mark_sync_error(self, athlete_id: str, error: str) -> None:
        """Persist sync failure metadata.

        Args:
            athlete_id: Athlete identifier.
            error: Error summary.
        """
        with connect(self.database_url, autocommit=True) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE google_sheets_sync_targets
                    SET last_run_at = NOW(),
                        last_status = 'error',
                        last_error = %s,
                        updated_at = NOW()
                    WHERE athlete_id = %s
                    """,
                    (error[:2000], athlete_id),
                )

    def get_status_rows(self) -> list[dict[str, Any]]:
        """Return status rows for all configured targets.

        Returns:
            list[dict[str, Any]]: Persisted status metadata.
        """
        with connect(self.database_url) as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT athlete_id, enabled, spreadsheet_id, range_name,
                           last_synced_activity_id, last_run_at, last_status,
                           last_error, updated_rows, updated_cells
                    FROM google_sheets_sync_targets
                    ORDER BY athlete_id
                    """)
                rows = cur.fetchall()

        result: list[dict[str, Any]] = []
        for row in rows:
            last_run_at = row[5]
            if isinstance(last_run_at, datetime):
                last_run = last_run_at.isoformat()
            else:
                last_run = ""

            result.append(
                {
                    "athlete_id": str(row[0]),
                    "enabled": bool(row[1]),
                    "spreadsheet_id": str(row[2]),
                    "range_name": str(row[3]),
                    "last_synced_activity_id": (
                        int(row[4]) if row[4] is not None else None
                    ),
                    "status": str(row[6]),
                    "last_run_at": last_run,
                    "last_error": str(row[7]),
                    "updated_rows": int(row[8]),
                    "updated_cells": int(row[9]),
                }
            )

        return result

    def upsert_target(self, target: GoogleSheetsSyncTarget) -> None:
        """Upsert one athlete target.

        Args:
            target: Target configuration.
        """
        with connect(self.database_url, autocommit=True) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO google_sheets_sync_targets (
                        athlete_id,
                        strava_refresh_token,
                        spreadsheet_id,
                        range_name,
                        enabled,
                        last_synced_activity_id
                    )
                    VALUES (%s, %s, %s, %s, %s, %s)
                    ON CONFLICT (athlete_id)
                    DO UPDATE SET
                        strava_refresh_token = EXCLUDED.strava_refresh_token,
                        spreadsheet_id = EXCLUDED.spreadsheet_id,
                        range_name = EXCLUDED.range_name,
                        enabled = EXCLUDED.enabled,
                        updated_at = NOW()
                    """,
                    (
                        target.athlete_id,
                        target.strava_refresh_token,
                        target.spreadsheet_id,
                        target.range_name,
                        target.enabled,
                        target.last_synced_activity_id,
                    ),
                )
