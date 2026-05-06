"""Chat and conversation API routes exposed by the backend."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response, status

from backend.app_state import AppState, get_app_state
from backend.schemas.chat import (
    ChatRequest,
    ChatResponse,
    ConversationDetail,
    ConversationSummary,
)

router = APIRouter(tags=["chat"])


@router.get("/conversations", response_model=list[ConversationSummary])
def list_conversations(
    state: AppState = Depends(get_app_state),
) -> list[ConversationSummary]:
    """Return the conversation list shown in the sidebar."""

    return state.conversation_service.list_conversations()


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
def get_conversation(
    conversation_id: str, state: AppState = Depends(get_app_state)
) -> ConversationDetail:
    """Return one conversation with its message history."""

    conversation = state.conversation_service.get_conversation(conversation_id)
    if conversation is None:
        raise ValueError(f"Unknown conversation: {conversation_id}")
    return conversation


@router.delete(
    "/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT
)
def delete_conversation(
    conversation_id: str, state: AppState = Depends(get_app_state)
) -> Response:
    """Delete a stored conversation and its associated messages."""

    deleted = state.conversation_service.delete_conversation(conversation_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found"
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/chat/send", response_model=ChatResponse)
async def send_chat(
    payload: ChatRequest, state: AppState = Depends(get_app_state)
) -> ChatResponse:
    """Send a non-streaming chat request through the active runtime."""

    settings = state.settings_service.get_settings()
    await state.runtime_manager.ensure_started(settings)
    return await state.chat_service.send_message(payload, settings)


@router.post("/chat/stream")
async def stream_chat(payload: ChatRequest, state: AppState = Depends(get_app_state)):
    """Send a streaming chat request and return SSE events to the client."""

    settings = state.settings_service.get_settings()
    await state.runtime_manager.ensure_started(settings)
    return await state.chat_service.stream_message(payload, settings)
