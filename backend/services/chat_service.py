"""Chat orchestration between conversations, attachments, and the runtime."""

from __future__ import annotations

import asyncio
import json
import re
from contextlib import suppress

import httpx
from fastapi.responses import StreamingResponse

from backend.config import CODE_CONTEXT_FLOOR, MAX_CONTEXT_LENGTH, AppSettings
from backend.schemas.chat import ChatRequest, ChatResponse, StreamEvent
from backend.services.attachment_service import AttachmentService
from backend.services.conversation_service import ConversationService
from backend.services.runtime_manager import RuntimeManager


class ChatService:
    """Coordinate conversations, attachments, and runtime calls for chat flows."""

    def __init__(
        self,
        conversation_service: ConversationService,
        runtime_manager: RuntimeManager,
        attachment_service: AttachmentService,
    ) -> None:
        self.conversation_service = conversation_service
        self.runtime_manager = runtime_manager
        self.attachment_service = attachment_service

    async def send_message(
        self, request: ChatRequest, settings: AppSettings
    ) -> ChatResponse:
        """Handle a one-shot chat request and persist both sides of the exchange."""

        conversation = self._ensure_conversation(request)
        resolved_attachments = self.attachment_service.resolve_attachments(
            request.attachments, settings
        )
        self.conversation_service.add_message(
            conversation.conversation_id,
            "user",
            request.content,
            attachments=[
                self.attachment_service.to_message_attachment(attachment)
                for attachment in resolved_attachments
            ],
        )

        response_text, runtime_used = await self._generate_reply(
            conversation.conversation_id,
            request,
            settings,
            resolved_attachments,
        )
        assistant_message = self.conversation_service.add_message(
            conversation.conversation_id,
            "assistant",
            response_text,
            reasoning_summary=None,
        )
        updated_conversation = self.conversation_service.get_conversation(
            conversation.conversation_id
        )
        assert updated_conversation is not None
        return ChatResponse(
            conversation=updated_conversation,
            assistant_message=assistant_message,
            runtime_used=runtime_used,
            used_web_retrieval=False,
        )

    async def stream_message(
        self, request: ChatRequest, settings: AppSettings
    ) -> StreamingResponse:
        """Stream a chat response over SSE while persisting the final assistant message."""

        conversation = self._ensure_conversation(request)
        resolved_attachments = self.attachment_service.resolve_attachments(
            request.attachments, settings
        )
        user_message = self.conversation_service.add_message(
            conversation.conversation_id,
            "user",
            request.content,
            attachments=[
                self.attachment_service.to_message_attachment(attachment)
                for attachment in resolved_attachments
            ],
        )

        async def event_stream():
            # Preserve partial output if the upstream stream fails after emitting tokens.
            yield self._sse(
                StreamEvent(
                    type="start",
                    conversation_id=conversation.conversation_id,
                    message_id=user_message.message_id,
                )
            )

            reasoning_summary = None
            reasoning_parts: list[str] = []
            response_parts: list[str] = []
            runtime_used = "mock"
            effective_settings = self._effective_runtime_settings(settings, request)
            stream_error_message: str | None = None
            saw_finish_reason = False

            await self.runtime_manager.ensure_started(effective_settings)
            runtime_health = await self.runtime_manager.health(effective_settings)
            if runtime_health.reachable:
                payload = self._build_runtime_payload(
                    conversation.conversation_id,
                    request,
                    effective_settings,
                    resolved_attachments,
                    stream=True,
                )
                stream_queue: asyncio.Queue[dict | None | Exception] = asyncio.Queue()
                parse_state = {"inside_think": False, "carry": ""}

                async def produce_runtime_chunks() -> None:
                    try:
                        async for chunk in self.runtime_manager.stream_chat_chunks(
                            effective_settings, payload
                        ):
                            await stream_queue.put(chunk)
                    except (httpx.HTTPError, json.JSONDecodeError) as error:
                        await stream_queue.put(error)
                    finally:
                        await stream_queue.put(None)

                producer = asyncio.create_task(produce_runtime_chunks())

                try:
                    while True:
                        chunk = await stream_queue.get()

                        if chunk is None:
                            break

                        if isinstance(chunk, Exception):
                            raise chunk

                        runtime_used = "llama-server"
                        # Normalized parsing keeps inline <think> tags compatible with models
                        # that do not emit a dedicated reasoning field.
                        choice = (chunk.get("choices") or [{}])[0]
                        delta = choice.get("delta") or {}
                        finish_reason = choice.get("finish_reason")
                        explicit_reasoning_delta = self._coerce_text_delta(
                            delta.get("reasoning_content")
                            or delta.get("reasoning")
                            or delta.get("thinking")
                            or delta.get("reasoning_text")
                        )
                        inline_reasoning_delta, content_delta = (
                            self._consume_think_markup(
                                self._coerce_text_delta(delta.get("content")),
                                parse_state,
                                collect_reasoning=request.thinking_mode == "thinking",
                            )
                        )
                        reasoning_delta = explicit_reasoning_delta
                        if (
                            request.thinking_mode == "thinking"
                            and inline_reasoning_delta
                        ):
                            reasoning_delta = (
                                f"{reasoning_delta}{inline_reasoning_delta}"
                            )

                        if reasoning_delta and request.thinking_mode == "thinking":
                            reasoning_parts.append(reasoning_delta)
                            reasoning_summary = "".join(reasoning_parts).strip()
                            if reasoning_summary:
                                yield self._sse(
                                    StreamEvent(
                                        type="reasoning_summary",
                                        conversation_id=conversation.conversation_id,
                                        reasoning_summary=reasoning_summary,
                                    )
                                )

                        if content_delta:
                            response_parts.append(content_delta)
                            yield self._sse(
                                StreamEvent(
                                    type="delta",
                                    conversation_id=conversation.conversation_id,
                                    delta=content_delta,
                                    runtime_used=runtime_used,
                                    used_web_retrieval=False,
                                )
                            )

                        if finish_reason is not None:
                            saw_finish_reason = True
                            trailing_reasoning, trailing_content = (
                                self._flush_think_markup(
                                    parse_state,
                                    collect_reasoning=request.thinking_mode
                                    == "thinking",
                                )
                            )
                            if (
                                trailing_reasoning
                                and request.thinking_mode == "thinking"
                            ):
                                reasoning_parts.append(trailing_reasoning)
                                reasoning_summary = "".join(reasoning_parts).strip()
                                if reasoning_summary:
                                    yield self._sse(
                                        StreamEvent(
                                            type="reasoning_summary",
                                            conversation_id=conversation.conversation_id,
                                            reasoning_summary=reasoning_summary,
                                        )
                                    )
                            if trailing_content:
                                response_parts.append(trailing_content)
                                yield self._sse(
                                    StreamEvent(
                                        type="delta",
                                        conversation_id=conversation.conversation_id,
                                        delta=trailing_content,
                                        runtime_used=runtime_used,
                                        used_web_retrieval=False,
                                    )
                                )
                            break
                except (httpx.HTTPError, json.JSONDecodeError):
                    runtime_used = "llama-server"
                    stream_error_message = await self._resolve_stream_error(
                        effective_settings,
                        "Streaming stopped unexpectedly before completion.",
                    )
                finally:
                    producer.cancel()
                    with suppress(asyncio.CancelledError):
                        await producer

                if not saw_finish_reason and stream_error_message is None:
                    stream_error_message = await self._resolve_stream_error(
                        effective_settings,
                        "Streaming stopped unexpectedly before completion.",
                    )

            if stream_error_message is not None:
                partial_response_text = "".join(response_parts).strip()
                partial_reasoning_summary = "".join(reasoning_parts).strip() or None
                if partial_response_text or partial_reasoning_summary:
                    self.conversation_service.add_message(
                        conversation.conversation_id,
                        "assistant",
                        partial_response_text,
                        reasoning_summary=partial_reasoning_summary,
                    )

                yield self._sse(
                    StreamEvent(
                        type="error",
                        conversation_id=conversation.conversation_id,
                        runtime_used=runtime_used,
                        error=stream_error_message,
                    )
                )
                return

            if not response_parts:
                response_text, runtime_used = await self._generate_reply(
                    conversation.conversation_id,
                    request,
                    effective_settings,
                    resolved_attachments,
                )
                for token in response_text.split():
                    chunk = token + " "
                    response_parts.append(chunk)
                    yield self._sse(
                        StreamEvent(
                            type="delta",
                            conversation_id=conversation.conversation_id,
                            delta=chunk,
                            runtime_used=runtime_used,
                            used_web_retrieval=False,
                        )
                    )
                    await asyncio.sleep(0.01)

            response_text = "".join(response_parts).strip()
            reasoning_summary = "".join(reasoning_parts).strip() or None

            assistant_message = self.conversation_service.add_message(
                conversation.conversation_id,
                "assistant",
                response_text,
                reasoning_summary=reasoning_summary,
            )

            yield self._sse(
                StreamEvent(
                    type="done",
                    conversation_id=conversation.conversation_id,
                    message_id=assistant_message.message_id,
                    runtime_used=runtime_used,
                    used_web_retrieval=False,
                )
            )

        return StreamingResponse(event_stream(), media_type="text/event-stream")

    def _ensure_conversation(self, request: ChatRequest):
        """Reuse the requested conversation or create a new titled draft."""

        if request.conversation_id:
            conversation = self.conversation_service.get_conversation(
                request.conversation_id
            )
            if conversation is not None:
                return conversation
        title = request.content.strip().splitlines()[0][:48] or "New Chat"
        return self.conversation_service.create_conversation(title)

    async def _generate_reply(
        self,
        conversation_id: str,
        request: ChatRequest,
        settings: AppSettings,
        attachments: list[dict],
    ) -> tuple[str, str]:
        """Generate one assistant reply using the runtime or the local mock fallback."""

        await self.runtime_manager.ensure_started(settings)
        runtime_health = await self.runtime_manager.health(settings)
        if runtime_health.reachable:
            payload = self._build_runtime_payload(
                conversation_id,
                request,
                settings,
                attachments,
                stream=False,
            )
            response = await self.runtime_manager.proxy_chat_stream(settings, payload)
            if response is not None and response.status_code < 400:
                body = response.json()
                content = body.get("choices", [{}])[0].get("message", {}).get("content")
                if content:
                    return content.strip(), "llama-server"

        attachment_note = ""
        if request.attachments:
            attachment_note = f" Attachments queued: {len(request.attachments)}."
        response = (
            "MyGPT backend scaffold is running. The persistent llama.cpp runtime is not reachable yet, "
            "so this response is coming from the local mock fallback."
            f"{attachment_note}"
        )
        return response, "mock"

    async def _resolve_stream_error(
        self, settings: AppSettings, fallback_message: str
    ) -> str:
        """Prefer a runtime failure summary over a generic stream error."""

        runtime_health = await self.runtime_manager.health(settings)
        if runtime_health.last_failure is not None:
            return runtime_health.last_failure.summary
        return fallback_message

    def _effective_runtime_settings(
        self, settings: AppSettings, request: ChatRequest
    ) -> AppSettings:
        """Increase runtime limits for prompts that look like code-generation tasks."""

        if not self._looks_like_code_request(request.content):
            return settings

        runtime = settings.runtime.model_copy(
            update={
                "context_length": min(
                    max(settings.runtime.context_length, CODE_CONTEXT_FLOOR),
                    MAX_CONTEXT_LENGTH,
                ),
                "n_predict": max(settings.runtime.n_predict, 4096),
            }
        )
        return settings.model_copy(update={"runtime": runtime})

    @staticmethod
    def _looks_like_code_request(content: str) -> bool:
        """Heuristically detect prompts that likely need higher code-friendly limits."""

        prompt = content.lower()
        code_signals = [
            "```",
            "html",
            "css",
            "javascript",
            "typescript",
            "python",
            "sql",
            "json",
            "xml",
            "bash",
            "react",
            "component",
            "function",
            "script",
            "generate code",
            "write code",
            "build a",
            "create a",
            "debug this code",
        ]
        if any(signal in prompt for signal in code_signals):
            return True

        return bool(
            re.search(
                r"\b(def|class|function|const|let|var|SELECT|INSERT|UPDATE)\b", content
            )
        )

    def _build_runtime_payload(
        self,
        conversation_id: str,
        request: ChatRequest,
        settings: AppSettings,
        attachments: list[dict],
        *,
        stream: bool,
    ) -> dict:
        """Build the OpenAI-compatible payload sent to llama.cpp."""

        messages = self._build_runtime_messages(
            conversation_id,
            request,
            settings,
            attachments,
        )
        return {
            "model": request.model_path or settings.selected_model_path,
            "stream": stream,
            "messages": messages,
            "temperature": settings.runtime.temperature,
            "top_k": settings.runtime.top_k,
            "top_p": settings.runtime.top_p,
            "n_predict": settings.runtime.n_predict,
        }

    def _build_runtime_messages(
        self,
        conversation_id: str,
        request: ChatRequest,
        settings: AppSettings,
        attachments: list[dict],
    ) -> list[dict]:
        """Build runtime messages from stored conversation history and current input."""

        conversation = self.conversation_service.get_conversation(conversation_id)
        messages: list[dict] = [
            {
                "role": "system",
                "content": self._build_system_prompt(
                    settings.prompt.system_prompt,
                    request.thinking_mode,
                ),
            }
        ]

        if conversation is None:
            messages.append(
                {
                    "role": "user",
                    "content": self._build_user_content(request.content, attachments),
                }
            )
            return messages

        for message in conversation.messages:
            content: str | list[dict]
            if message.role == "user" and message.content == request.content:
                content = self._build_user_content(request.content, attachments)
            else:
                content = self._build_history_content(
                    message.content,
                    message.attachments,
                )

            messages.append(
                {
                    "role": message.role,
                    "content": content,
                }
            )

        return messages

    @staticmethod
    def _build_system_prompt(base_prompt: str, thinking_mode: str) -> str:
        """Append output-formatting instructions to the configured system prompt."""

        code_formatting_instruction = (
            "When you generate code, always place it inside fenced markdown code blocks. "
            "Include the language name after the opening backticks when you know it. "
            "Do not present generated code as plain paragraph text."
        )
        html_preview_instruction = (
            "When you generate HTML code, tell the user they can use the Preview button shown on the HTML code block. "
            "Do not default to telling them to save it as an .html file unless they explicitly ask how to save or export it."
        )

        if thinking_mode == "no_thinking":
            return (
                f"{base_prompt}\n"
                "Thinking mode is off. Do not emit reasoning, reasoning_content, thinking traces, or <think> blocks. "
                "Reply directly with the final answer only.\n"
                f"{code_formatting_instruction}\n"
                f"{html_preview_instruction}"
            )

        return (
            f"{base_prompt}\n"
            "Thinking mode is on. If the model supports separate visible reasoning output, keep it brief and user-safe.\n"
            f"{code_formatting_instruction}\n"
            f"{html_preview_instruction}"
        )

    def _build_history_content(
        self,
        content: str,
        attachments: list,
    ) -> str:
        """Fold attachment context into a stored message for replay to the runtime."""

        if not attachments:
            return content

        attachment_lines = []
        for attachment in attachments:
            filename = (
                attachment.filename
                if hasattr(attachment, "filename")
                else attachment.get("filename", "attachment")
            )
            kind = (
                attachment.kind
                if hasattr(attachment, "kind")
                else attachment.get("kind", "file")
            )
            preview = (
                attachment.preview_text
                if hasattr(attachment, "preview_text")
                else attachment.get("preview_text")
            )
            line = f"- {kind}: {filename}"
            if preview:
                line += f"\n  preview: {preview}"
            attachment_lines.append(line)

        return f"{content}\n\nAttachments from this message:\n" + "\n".join(
            attachment_lines
        )

    @staticmethod
    def _coerce_text_delta(value: object) -> str:
        """Normalize different streaming delta shapes into plain text."""

        if isinstance(value, str):
            return value

        if isinstance(value, list):
            parts: list[str] = []
            for item in value:
                if isinstance(item, str):
                    parts.append(item)
                elif isinstance(item, dict):
                    text = item.get("text")
                    if isinstance(text, str):
                        parts.append(text)
            return "".join(parts)

        return ""

    def _consume_think_markup(
        self,
        text: str,
        state: dict[str, object],
        *,
        collect_reasoning: bool,
    ) -> tuple[str, str]:
        """Split visible content from inline <think> reasoning markup."""

        if not text:
            return "", ""

        open_tag = "<think>"
        close_tag = "</think>"
        buffer = f"{state['carry']}{text}"
        state["carry"] = ""
        reasoning_parts: list[str] = []
        content_parts: list[str] = []

        while buffer:
            if bool(state["inside_think"]):
                close_index = buffer.find(close_tag)
                if close_index != -1:
                    if collect_reasoning:
                        reasoning_parts.append(buffer[:close_index])
                    buffer = buffer[close_index + len(close_tag) :]
                    state["inside_think"] = False
                    continue

                safe_text, carry = self._split_partial_tag(buffer, close_tag)
                if collect_reasoning:
                    reasoning_parts.append(safe_text)
                state["carry"] = carry
                break

            open_index = buffer.find(open_tag)
            if open_index != -1:
                content_parts.append(buffer[:open_index])
                buffer = buffer[open_index + len(open_tag) :]
                state["inside_think"] = True
                continue

            safe_text, carry = self._split_partial_tag(buffer, open_tag)
            content_parts.append(safe_text)
            state["carry"] = carry
            break

        return "".join(reasoning_parts), "".join(content_parts)

    @staticmethod
    def _flush_think_markup(
        state: dict[str, object], *, collect_reasoning: bool
    ) -> tuple[str, str]:
        """Flush any partial think-tag carry-over when a stream terminates."""

        carry = str(state.get("carry") or "")
        state["carry"] = ""
        if not carry:
            return "", ""

        if bool(state.get("inside_think")):
            return (carry, "") if collect_reasoning else ("", "")

        return "", carry

    @staticmethod
    def _split_partial_tag(text: str, tag: str) -> tuple[str, str]:
        """Split trailing partial markup from safe text content."""

        max_suffix = min(len(text), len(tag) - 1)
        for suffix_length in range(max_suffix, 0, -1):
            suffix = text[-suffix_length:]
            if tag.startswith(suffix):
                return text[:-suffix_length], suffix
        return text, ""

    def _build_user_content(
        self, user_text: str, attachments: list[dict]
    ) -> str | list[dict]:
        """Build the current user message content, including multimodal attachments."""

        image_attachments = [
            attachment for attachment in attachments if attachment["kind"] == "image"
        ]

        text_sections = [user_text.strip()]
        for attachment in attachments:
            if attachment["kind"] in {"text", "document"} and attachment.get(
                "preview_text"
            ):
                text_sections.append(
                    f"Attached file '{attachment['filename']}' content preview:\n{attachment['preview_text']}"
                )
            elif attachment["kind"] == "audio":
                text_sections.append(
                    f"Attached audio file '{attachment['filename']}' requires transcription before use."
                )

        merged_text = "\n\n".join(section for section in text_sections if section)
        if not image_attachments:
            return merged_text

        content: list[dict] = []
        if merged_text:
            content.append({"type": "text", "text": merged_text})
        for attachment in image_attachments:
            content.append(
                {
                    "type": "image_url",
                    "image_url": {
                        "url": self.attachment_service.image_data_url(attachment)
                    },
                }
            )
        return content

    @staticmethod
    def _sse(event: StreamEvent) -> str:
        """Serialize one stream event as a server-sent events payload."""

        return f"data: {json.dumps(event.model_dump(mode='json'), default=str)}\n\n"
