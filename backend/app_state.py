"""Shared application state for FastAPI dependency injection."""

from __future__ import annotations

from dataclasses import dataclass

from backend.services.attachment_service import AttachmentService
from backend.services.chat_service import ChatService
from backend.services.conversation_service import ConversationService
from backend.services.model_discovery import ModelDiscoveryService
from backend.services.runtime_manager import RuntimeManager
from backend.services.settings_service import SettingsService
from backend.services.transcription_service import TranscriptionService
from backend.storage.db import Database


@dataclass(slots=True)
class AppState:
    """Container for application-wide services shared by the API layer."""

    database: Database
    settings_service: SettingsService
    model_discovery_service: ModelDiscoveryService
    runtime_manager: RuntimeManager
    conversation_service: ConversationService
    attachment_service: AttachmentService
    transcription_service: TranscriptionService
    chat_service: ChatService


app_state: AppState | None = None


def get_app_state() -> AppState:
    """Return the initialized application state or raise if startup failed."""

    if app_state is None:
        raise RuntimeError("Application state has not been initialized")
    return app_state
