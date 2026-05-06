"""Background transcription job orchestration for uploaded audio."""

from __future__ import annotations

import asyncio
from pathlib import Path

from backend.storage.db import Database


class TranscriptionService:
    """Manage placeholder transcription jobs for uploaded audio files."""

    def __init__(self, database: Database) -> None:
        self.database = database

    async def start_job(self, filename: str, file_path: str) -> dict:
        """Create a transcription job record and schedule background processing."""

        job = self.database.create_transcription_job(filename)
        asyncio.create_task(self._run_job(job["job_id"], Path(file_path)))
        return job

    def get_job(self, job_id: str) -> dict | None:
        """Return one transcription job record if it exists."""

        return self.database.get_transcription_job(job_id)

    async def _run_job(self, job_id: str, file_path: Path) -> None:
        """Simulate background transcription until a real engine is wired in."""

        self.database.update_transcription_job(
            job_id, status="processing", progress=0.15
        )
        await asyncio.sleep(0.2)
        try:
            transcript = (
                "Transcription pipeline is scaffolded. Install faster-whisper and wire a local model to replace this placeholder transcript.\n\n"
                f"File queued: {file_path.name}"
            )
            self.database.update_transcription_job(
                job_id, status="completed", progress=1.0, transcript=transcript
            )
        except (OSError, RuntimeError) as exc:  # pragma: no cover - defensive path
            self.database.update_transcription_job(
                job_id, status="failed", progress=1.0, error=str(exc)
            )
