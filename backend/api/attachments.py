"""Attachment API routes for uploads and transcription status."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, UploadFile

from backend.app_state import AppState, get_app_state

router = APIRouter(prefix="/attachments", tags=["attachments"])


@router.post("/process")
async def process_attachment(
    file: UploadFile = File(...),
    state: AppState = Depends(get_app_state),
) -> dict:
    """Persist an uploaded attachment and start transcription for audio files."""

    settings = state.settings_service.get_settings()
    attachment = await state.attachment_service.persist_upload(file, settings)
    if attachment["kind"] == "audio":
        job = await state.transcription_service.start_job(
            attachment["filename"], attachment["path"]
        )
        attachment["transcription_job_id"] = job["job_id"]
    return attachment


@router.get("/transcription/{job_id}")
def get_transcription(job_id: str, state: AppState = Depends(get_app_state)) -> dict:
    """Return the status or result of an audio transcription job."""

    job = state.transcription_service.get_job(job_id)
    if job is None:
        return {"status": "missing", "job_id": job_id}
    return job
