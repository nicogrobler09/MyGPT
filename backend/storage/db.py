"""SQLite persistence helpers for settings, conversations, and jobs."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator
from uuid import uuid4

from backend.config import (
    AppSettings,
    default_app_settings,
    get_environment_settings,
)
from backend.services.model_discovery import ModelDiscoveryService


def utcnow_iso() -> str:
    """Return the current UTC timestamp as an ISO-8601 string."""

    return datetime.now(timezone.utc).isoformat()


def _normalize_model_selection(settings: AppSettings) -> AppSettings:
    """Persist the first discovered model when no valid selection is stored."""

    discovered_models = ModelDiscoveryService().discover(
        settings.models_root,
        settings.selected_model_path,
    )
    if not discovered_models:
        settings.selected_model_path = ""
        settings.selected_mmproj_path = ""
        return settings

    selected_model = next(
        (
            model
            for model in discovered_models
            if model.model_path == settings.selected_model_path
        ),
        discovered_models[0],
    )
    settings.selected_model_path = selected_model.model_path
    settings.selected_mmproj_path = selected_model.mmproj_path or ""
    return settings


class Database:
    """Low-level SQLite access layer for settings, conversations, and jobs."""

    def __init__(self, db_path: Path | None = None) -> None:
        env = get_environment_settings()
        self.db_path = db_path or env.db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """Yield a transaction-scoped SQLite connection with row access by name."""

        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            connection.commit()
        finally:
            connection.close()

    def initialize(self) -> None:
        """Create database tables and seed default app settings when missing."""

        with self.connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS conversations (
                    conversation_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS messages (
                    message_id TEXT PRIMARY KEY,
                    conversation_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    reasoning_summary TEXT,
                    attachments_json TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(conversation_id) REFERENCES conversations(conversation_id)
                );

                CREATE INDEX IF NOT EXISTS idx_messages_conversation
                ON messages(conversation_id, created_at);

                CREATE TABLE IF NOT EXISTS transcription_jobs (
                    job_id TEXT PRIMARY KEY,
                    filename TEXT NOT NULL,
                    status TEXT NOT NULL,
                    progress REAL NOT NULL DEFAULT 0,
                    transcript TEXT,
                    error TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )

        if self.get_json("app_settings") is None:
            self.set_json(
                "app_settings", default_app_settings().model_dump(mode="json")
            )

    def get_json(self, key: str) -> Any:
        """Read a JSON value from the settings table by key."""

        with self.connect() as connection:
            row = connection.execute(
                "SELECT value FROM settings WHERE key = ?", (key,)
            ).fetchone()
        if row is None:
            return None
        return json.loads(row["value"])

    def set_json(self, key: str, value: Any) -> None:
        """Upsert a JSON-serializable value in the settings table."""

        payload = json.dumps(value)
        with self.connect() as connection:
            connection.execute(
                """
                INSERT INTO settings(key, value, updated_at)
                VALUES(?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (key, payload, utcnow_iso()),
            )

    def load_settings(self) -> AppSettings:
        """Load persisted app settings and apply lightweight migrations."""

        raw = self.get_json("app_settings")
        if raw is None:
            settings = default_app_settings()
            self.set_json("app_settings", settings.model_dump(mode="json"))
            return settings
        settings = _normalize_model_selection(AppSettings.model_validate(raw))
        if settings.model_dump(mode="json") != raw:
            self.set_json("app_settings", settings.model_dump(mode="json"))
        return settings

    def save_settings(self, settings: AppSettings) -> AppSettings:
        """Persist the application settings snapshot and return it."""

        self.set_json("app_settings", settings.model_dump(mode="json"))
        return settings

    def create_conversation(self, title: str) -> dict[str, Any]:
        """Insert a new conversation row and return its serialized payload."""

        conversation_id = str(uuid4())
        timestamp = utcnow_iso()
        with self.connect() as connection:
            connection.execute(
                "INSERT INTO conversations(conversation_id, title, created_at, updated_at) VALUES(?, ?, ?, ?)",
                (conversation_id, title, timestamp, timestamp),
            )
        return {
            "conversation_id": conversation_id,
            "title": title,
            "created_at": timestamp,
            "updated_at": timestamp,
        }

    def list_conversations(self) -> list[dict[str, Any]]:
        """Return raw conversation rows ordered by most recent activity."""

        with self.connect() as connection:
            rows = connection.execute(
                "SELECT conversation_id, title, created_at, updated_at FROM conversations ORDER BY updated_at DESC"
            ).fetchall()
        return [dict(row) for row in rows]

    def get_conversation(self, conversation_id: str) -> dict[str, Any] | None:
        """Return one conversation and its raw stored messages."""

        with self.connect() as connection:
            conversation = connection.execute(
                "SELECT conversation_id, title, created_at, updated_at FROM conversations WHERE conversation_id = ?",
                (conversation_id,),
            ).fetchone()
            if conversation is None:
                return None
            messages = connection.execute(
                "SELECT message_id, role, content, reasoning_summary, attachments_json, created_at FROM messages WHERE conversation_id = ? ORDER BY created_at ASC",
                (conversation_id,),
            ).fetchall()
        return {
            **dict(conversation),
            "messages": [
                {
                    **dict(message),
                    "attachments": json.loads(message["attachments_json"]),
                }
                for message in messages
            ],
        }

    def delete_conversation(self, conversation_id: str) -> bool:
        """Delete a conversation and its messages, returning whether anything changed."""

        with self.connect() as connection:
            deleted_messages = connection.execute(
                "DELETE FROM messages WHERE conversation_id = ?",
                (conversation_id,),
            )
            deleted_conversations = connection.execute(
                "DELETE FROM conversations WHERE conversation_id = ?",
                (conversation_id,),
            )
        return deleted_conversations.rowcount > 0 or deleted_messages.rowcount > 0

    def add_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        reasoning_summary: str | None = None,
        attachments: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Insert a message row and bump the parent conversation timestamp."""

        message_id = str(uuid4())
        timestamp = utcnow_iso()
        attachments_json = json.dumps(attachments or [])
        with self.connect() as connection:
            connection.execute(
                """
                INSERT INTO messages(message_id, conversation_id, role, content, reasoning_summary, attachments_json, created_at)
                VALUES(?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    message_id,
                    conversation_id,
                    role,
                    content,
                    reasoning_summary,
                    attachments_json,
                    timestamp,
                ),
            )
            connection.execute(
                "UPDATE conversations SET updated_at = ? WHERE conversation_id = ?",
                (timestamp, conversation_id),
            )
        return {
            "message_id": message_id,
            "role": role,
            "content": content,
            "reasoning_summary": reasoning_summary,
            "attachments": attachments or [],
            "created_at": timestamp,
        }

    def create_transcription_job(self, filename: str) -> dict[str, Any]:
        """Insert a queued transcription job for an uploaded audio file."""

        job_id = str(uuid4())
        timestamp = utcnow_iso()
        with self.connect() as connection:
            connection.execute(
                """
                INSERT INTO transcription_jobs(job_id, filename, status, progress, transcript, error, created_at, updated_at)
                VALUES(?, ?, 'queued', 0, NULL, NULL, ?, ?)
                """,
                (job_id, filename, timestamp, timestamp),
            )
        return {
            "job_id": job_id,
            "filename": filename,
            "status": "queued",
            "progress": 0.0,
        }

    def update_transcription_job(
        self,
        job_id: str,
        *,
        status: str,
        progress: float,
        transcript: str | None = None,
        error: str | None = None,
    ) -> None:
        """Update the status fields for a transcription job."""

        with self.connect() as connection:
            connection.execute(
                """
                UPDATE transcription_jobs
                SET status = ?, progress = ?, transcript = ?, error = ?, updated_at = ?
                WHERE job_id = ?
                """,
                (status, progress, transcript, error, utcnow_iso(), job_id),
            )

    def get_transcription_job(self, job_id: str) -> dict[str, Any] | None:
        """Return one transcription job row if it exists."""

        with self.connect() as connection:
            row = connection.execute(
                "SELECT * FROM transcription_jobs WHERE job_id = ?",
                (job_id,),
            ).fetchone()
        return dict(row) if row else None
