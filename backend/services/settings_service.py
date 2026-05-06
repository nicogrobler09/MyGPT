"""Service-layer access to persisted application settings."""

from __future__ import annotations

from backend.config import AppSettings, default_app_settings
from backend.storage.db import Database


class SettingsService:
    """Facade around persisted application settings."""

    def __init__(self, database: Database) -> None:
        self.database = database

    def get_settings(self) -> AppSettings:
        """Load the current application settings from storage."""

        return self.database.load_settings()

    def update_settings(self, settings: AppSettings) -> AppSettings:
        """Persist a new application settings snapshot."""

        return self.database.save_settings(settings)

    def reset(self) -> AppSettings:
        """Replace persisted settings with the built-in defaults."""

        defaults = default_app_settings()
        return self.database.save_settings(defaults)
