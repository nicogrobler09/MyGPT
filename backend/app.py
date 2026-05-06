"""FastAPI application assembly and lifespan wiring for MyGPT."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend import app_state as app_state_module
from backend.api.attachments import router as attachments_router
from backend.api.chat import router as chat_router
from backend.api.health import router as health_router
from backend.api.models import router as models_router
from backend.api.preview import router as preview_router
from backend.api.settings import router as settings_router
from backend.services.attachment_service import AttachmentService
from backend.services.chat_service import ChatService
from backend.services.conversation_service import ConversationService
from backend.services.model_discovery import ModelDiscoveryService
from backend.services.runtime_manager import RuntimeManager
from backend.services.settings_service import SettingsService
from backend.services.transcription_service import TranscriptionService
from backend.storage.db import Database


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Initialize shared services for the app lifetime and stop them on shutdown."""

    database = Database()
    database.initialize()
    settings_service = SettingsService(database)
    runtime_manager = RuntimeManager()
    conversation_service = ConversationService(database)
    attachment_service = AttachmentService()
    transcription_service = TranscriptionService(database)
    chat_service = ChatService(
        conversation_service,
        runtime_manager,
        attachment_service,
    )

    app_state_module.app_state = app_state_module.AppState(
        database=database,
        settings_service=settings_service,
        model_discovery_service=ModelDiscoveryService(),
        runtime_manager=runtime_manager,
        conversation_service=conversation_service,
        attachment_service=attachment_service,
        transcription_service=transcription_service,
        chat_service=chat_service,
    )
    try:
        settings = settings_service.get_settings()
        await runtime_manager.ensure_started(settings)
        yield
    finally:
        await runtime_manager.stop()


app = FastAPI(title="MyGPT Backend", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router)
app.include_router(settings_router)
app.include_router(models_router)
app.include_router(chat_router)
app.include_router(attachments_router)
app.include_router(preview_router)
