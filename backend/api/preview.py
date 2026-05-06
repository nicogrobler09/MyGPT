"""Preview API routes for temporary HTML render artifacts."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from backend.config import get_environment_settings

router = APIRouter(prefix="/preview", tags=["preview"])


class HtmlPreviewRequest(BaseModel):
    """Payload used to write a temporary HTML preview file."""

    html: str


@router.post("/html")
def create_html_preview(payload: HtmlPreviewRequest) -> dict[str, str]:
    """Create a temporary HTML file and return the URL used to open it."""

    html = payload.html.strip()
    if not html:
        raise HTTPException(status_code=400, detail="HTML content is required")

    environment = get_environment_settings()
    preview_path = environment.temp_dir / "temporary.html"
    preview_path.write_text(payload.html, encoding="utf-8")
    return {
        "path": str(preview_path),
        "preview_url": "/preview/html/temporary.html",
    }


@router.get("/html/temporary.html")
def get_html_preview() -> FileResponse:
    """Serve the current temporary HTML preview file if it exists."""

    environment = get_environment_settings()
    preview_path = environment.temp_dir / "temporary.html"
    if not preview_path.exists():
        raise HTTPException(status_code=404, detail="Preview file not found")
    return FileResponse(preview_path, media_type="text/html")
