"""Model discovery API routes for local GGUF model listings."""

from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter, Depends

from backend.app_state import AppState, get_app_state

router = APIRouter(prefix="/models", tags=["models"])


@router.get("")
def list_models(state: AppState = Depends(get_app_state)) -> list[dict]:
    """List discovered model files under the configured models root."""

    settings = state.settings_service.get_settings()
    models = state.model_discovery_service.discover(
        settings.models_root,
        settings.selected_model_path,
    )
    return [asdict(model) for model in models]


@router.get("/discover")
def discover_models(state: AppState = Depends(get_app_state)) -> dict:
    """Return discovered models together with models-root status metadata."""

    settings = state.settings_service.get_settings()
    models = state.model_discovery_service.discover(
        settings.models_root,
        settings.selected_model_path,
    )
    return {
        "models": [asdict(model) for model in models],
        "count": len(models),
        "models_root": settings.models_root,
        "models_root_exists": state.model_discovery_service.models_root_exists(
            settings.models_root
        ),
    }
