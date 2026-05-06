"""Settings API routes for reading and updating application settings."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from backend.app_state import AppState, get_app_state
from backend.config import AppSettings

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("", response_model=AppSettings)
def get_settings(state: AppState = Depends(get_app_state)) -> AppSettings:
    """Return the persisted application settings."""

    return state.settings_service.get_settings()


@router.put("", response_model=AppSettings)
def update_settings(
    payload: AppSettings, state: AppState = Depends(get_app_state)
) -> AppSettings:
    """Persist a full settings payload and return the stored result."""

    return state.settings_service.update_settings(payload)


@router.post("/reset", response_model=AppSettings)
def reset_settings(state: AppState = Depends(get_app_state)) -> AppSettings:
    """Restore the built-in default application settings."""

    return state.settings_service.reset()
