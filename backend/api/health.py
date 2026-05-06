"""Health API routes for application and runtime status."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from backend.app_state import AppState, get_app_state

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/app")
async def app_health(state: AppState = Depends(get_app_state)) -> dict:
    """Report basic application readiness and runtime launch metadata."""

    settings = state.settings_service.get_settings()
    return {
        "status": "ready",
        "app_name": settings.app_name,
        "runtime_command_preview": state.runtime_manager.render_command_preview(
            settings
        ),
    }


@router.get("/runtime")
async def runtime_health(state: AppState = Depends(get_app_state)):
    """Report the health of the local llama.cpp runtime process."""

    settings = state.settings_service.get_settings()
    return await state.runtime_manager.health(settings)
