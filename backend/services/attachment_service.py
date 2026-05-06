"""Attachment persistence and adaptation for chat and multimodal requests."""

from __future__ import annotations

import base64
import mimetypes
import shutil
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException, UploadFile, status

from backend.config import AppSettings, get_environment_settings


class AttachmentService:
    """Persist uploaded files and adapt them for chat/runtime consumption."""

    def __init__(self) -> None:
        self.environment = get_environment_settings()

    async def persist_upload(self, upload: UploadFile, settings: AppSettings) -> dict:
        """Store an uploaded file on disk and return attachment metadata."""

        suffix = Path(upload.filename or "").suffix.lower()
        kind = self._classify_extension(suffix, settings)
        raw_bytes = await upload.read()
        limit_mb = (
            settings.attachments.max_audio_size_mb
            if kind == "audio"
            else settings.attachments.max_file_size_mb
        )
        if len(raw_bytes) > limit_mb * 1024 * 1024:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File exceeds the {limit_mb} MB limit.",
            )

        attachment_id = str(uuid4())
        target_dir = self.environment.attachments_dir / attachment_id
        target_dir.mkdir(parents=True, exist_ok=True)
        filename = upload.filename or f"attachment{suffix}"
        target_path = target_dir / filename
        with target_path.open("wb") as handle:
            handle.write(raw_bytes)

        preview_text = None
        if kind in {"text", "document"}:
            try:
                preview_text = raw_bytes[:4000].decode("utf-8")
            except UnicodeDecodeError:
                preview_text = None

        return {
            "attachment_id": attachment_id,
            "kind": kind,
            "filename": filename,
            "content_type": upload.content_type,
            "size_bytes": len(raw_bytes),
            "preview_text": preview_text,
            "thumbnail_url": None,
            "path": str(target_path),
        }

    def resolve_attachment(self, attachment_id: str, settings: AppSettings) -> dict:
        """Load a stored attachment and rebuild the metadata used by the app."""

        target_dir = self.environment.attachments_dir / attachment_id
        if not target_dir.exists():
            raise HTTPException(
                status_code=404, detail=f"Attachment {attachment_id} was not found."
            )

        files = [path for path in target_dir.iterdir() if path.is_file()]
        if not files:
            raise HTTPException(
                status_code=404,
                detail=f"Attachment {attachment_id} has no file payload.",
            )

        target_path = files[0]
        suffix = target_path.suffix.lower()
        kind = self._classify_extension(suffix, settings)
        content_type = (
            mimetypes.guess_type(target_path.name)[0] or "application/octet-stream"
        )
        raw_bytes = target_path.read_bytes()

        preview_text = None
        if kind in {"text", "document"}:
            try:
                preview_text = raw_bytes[:4000].decode("utf-8")
            except UnicodeDecodeError:
                preview_text = None

        return {
            "attachment_id": attachment_id,
            "kind": kind,
            "filename": target_path.name,
            "content_type": content_type,
            "size_bytes": len(raw_bytes),
            "preview_text": preview_text,
            "thumbnail_url": None,
            "path": str(target_path),
        }

    def resolve_attachments(
        self, attachment_ids: list[str], settings: AppSettings
    ) -> list[dict]:
        """Resolve a list of attachment identifiers into attachment payloads."""

        return [
            self.resolve_attachment(attachment_id, settings)
            for attachment_id in attachment_ids
        ]

    @staticmethod
    def to_message_attachment(resolved_attachment: dict) -> dict:
        """Trim a resolved attachment down to the message-safe schema fields."""

        return {
            "attachment_id": resolved_attachment["attachment_id"],
            "kind": resolved_attachment["kind"],
            "filename": resolved_attachment["filename"],
            "content_type": resolved_attachment.get("content_type"),
            "size_bytes": resolved_attachment["size_bytes"],
            "preview_text": resolved_attachment.get("preview_text"),
            "thumbnail_url": resolved_attachment.get("thumbnail_url"),
        }

    @staticmethod
    def image_data_url(resolved_attachment: dict) -> str:
        """Encode an image attachment as a data URL for multimodal requests."""

        raw_bytes = Path(resolved_attachment["path"]).read_bytes()
        encoded = base64.b64encode(raw_bytes).decode("ascii")
        content_type = resolved_attachment.get("content_type") or "image/png"
        return f"data:{content_type};base64,{encoded}"

    def remove_attachment(self, attachment_id: str) -> None:
        """Delete a stored attachment directory if it exists."""

        target_dir = self.environment.attachments_dir / attachment_id
        if target_dir.exists():
            shutil.rmtree(target_dir, ignore_errors=True)

    @staticmethod
    def _classify_extension(extension: str, settings: AppSettings) -> str:
        """Map a file extension to the internal attachment kind."""

        if extension in settings.attachments.allowed_image_extensions:
            return "image"
        if extension in settings.attachments.allowed_audio_extensions:
            return "audio"
        if extension in settings.attachments.allowed_text_extensions:
            return "document" if extension == ".pdf" else "text"
        raise HTTPException(
            status_code=415, detail=f"Unsupported attachment type: {extension}"
        )
