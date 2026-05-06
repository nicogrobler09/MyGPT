"""Conversation service helpers that adapt database rows into schemas."""

from __future__ import annotations

from datetime import datetime, timezone

from backend.schemas.chat import ConversationDetail, ConversationSummary, MessagePayload
from backend.storage.db import Database


def _group_label(iso_timestamp: str) -> str:
    """Map a timestamp to the sidebar grouping labels used in the UI."""

    updated_at = datetime.fromisoformat(iso_timestamp)
    now = datetime.now(timezone.utc)
    age_days = (now - updated_at).days
    if age_days <= 1:
        return "Today"
    if age_days <= 7:
        return "This week"
    if age_days <= 31:
        return "This month"
    return "Older"


class ConversationService:
    """Translate database conversation rows into API-facing schema models."""

    def __init__(self, database: Database) -> None:
        self.database = database

    def list_conversations(self) -> list[ConversationSummary]:
        """Return sidebar-ready summaries for all stored conversations."""

        rows = self.database.list_conversations()
        return [
            ConversationSummary(
                conversation_id=row["conversation_id"],
                title=row["title"],
                created_at=datetime.fromisoformat(row["created_at"]),
                updated_at=datetime.fromisoformat(row["updated_at"]),
                group_label=_group_label(row["updated_at"]),
            )
            for row in rows
        ]

    def create_conversation(self, title: str) -> ConversationDetail:
        """Create a new empty conversation with the provided title."""

        created = self.database.create_conversation(title)
        return ConversationDetail(
            conversation_id=created["conversation_id"],
            title=created["title"],
            created_at=datetime.fromisoformat(created["created_at"]),
            updated_at=datetime.fromisoformat(created["updated_at"]),
            group_label=_group_label(created["updated_at"]),
            messages=[],
        )

    def get_conversation(self, conversation_id: str) -> ConversationDetail | None:
        """Return one conversation and deserialize its stored messages."""

        row = self.database.get_conversation(conversation_id)
        if row is None:
            return None
        messages = [
            MessagePayload(
                message_id=message["message_id"],
                role=message["role"],
                content=message["content"],
                reasoning_summary=message["reasoning_summary"],
                attachments=message["attachments"],
                created_at=datetime.fromisoformat(message["created_at"]),
            )
            for message in row["messages"]
        ]
        return ConversationDetail(
            conversation_id=row["conversation_id"],
            title=row["title"],
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
            group_label=_group_label(row["updated_at"]),
            messages=messages,
        )

    def delete_conversation(self, conversation_id: str) -> bool:
        """Delete a conversation and return whether anything was removed."""

        return self.database.delete_conversation(conversation_id)

    def add_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        reasoning_summary: str | None = None,
        attachments: list[dict] | None = None,
    ) -> MessagePayload:
        """Append a message to a conversation and return the schema model."""

        row = self.database.add_message(
            conversation_id,
            role=role,
            content=content,
            reasoning_summary=reasoning_summary,
            attachments=attachments,
        )
        return MessagePayload(
            message_id=row["message_id"],
            role=row["role"],
            content=row["content"],
            reasoning_summary=row["reasoning_summary"],
            attachments=row["attachments"],
            created_at=datetime.fromisoformat(row["created_at"]),
        )
