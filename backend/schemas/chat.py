"""Pydantic schemas for chat, conversation, and runtime API payloads."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

AttachmentKind = Literal["image", "audio", "text", "document"]
ThinkingMode = Literal["thinking", "no_thinking"]
RuntimeFailureKind = Literal["timeout", "process-exit", "resource-issue"]
StreamEventType = Literal[
    "start",
    "delta",
    "reasoning_summary",
    "attachment_status",
    "done",
    "cancelled",
    "error",
]


class AttachmentReference(BaseModel):
    attachment_id: str
    kind: AttachmentKind
    filename: str
    content_type: str | None = None
    size_bytes: int
    preview_text: str | None = None
    thumbnail_url: str | None = None


class MessagePayload(BaseModel):
    message_id: str
    role: Literal["user", "assistant", "system"]
    content: str
    created_at: datetime
    reasoning_summary: str | None = None
    attachments: list[AttachmentReference] = Field(default_factory=list)


class ConversationSummary(BaseModel):
    conversation_id: str
    title: str
    updated_at: datetime
    created_at: datetime
    group_label: str
    selected: bool = False


class ConversationDetail(ConversationSummary):
    messages: list[MessagePayload] = Field(default_factory=list)


class ChatRequest(BaseModel):
    conversation_id: str | None = None
    content: str = Field(min_length=1)
    thinking_mode: ThinkingMode = "thinking"
    web_enabled: bool = False
    model_path: str | None = None
    attachments: list[str] = Field(default_factory=list)


class ChatResponse(BaseModel):
    conversation: ConversationDetail
    assistant_message: MessagePayload
    runtime_used: Literal["llama-server", "llama-mtmd-cli", "mock"]
    used_web_retrieval: bool = False


class StreamEvent(BaseModel):
    type: StreamEventType
    conversation_id: str
    message_id: str | None = None
    delta: str | None = None
    reasoning_summary: str | None = None
    runtime_used: str | None = None
    used_web_retrieval: bool | None = None
    error: str | None = None
    created_at: datetime = Field(default_factory=datetime.utcnow)


class HealthState(BaseModel):
    status: Literal["ready", "degraded", "offline"]
    detail: str


class RuntimeFailure(BaseModel):
    kind: RuntimeFailureKind
    summary: str
    detail: str
    exit_code: int | None = None
    observed_at: datetime = Field(default_factory=datetime.utcnow)


class RuntimeHealth(BaseModel):
    state: HealthState
    process_running: bool
    reachable: bool
    selected_model_path: str
    selected_mmproj_path: str | None = None
    last_failure: RuntimeFailure | None = None
