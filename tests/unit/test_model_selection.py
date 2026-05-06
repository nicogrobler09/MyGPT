"""Unit tests for discovered-model selection and normalization behavior."""

from __future__ import annotations

from pathlib import Path

from backend.config import default_app_settings
from backend.services.model_discovery import ModelDiscoveryService
from backend.storage.db import _normalize_model_selection


def _write_gguf(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"gguf")
    return path


def test_discover_ignores_mmproj_files_and_marks_selected_model(tmp_path: Path) -> None:
    models_root = tmp_path / "models"
    alpha_model = _write_gguf(models_root / "alpha.gguf")
    _write_gguf(models_root / "alpha-mmproj.gguf")
    beta_model = _write_gguf(models_root / "beta.gguf")

    discovered = ModelDiscoveryService().discover(
        str(models_root),
        str(beta_model),
    )

    assert [Path(model.model_path).name for model in discovered] == [
        "beta.gguf",
        "alpha.gguf",
    ]
    assert discovered[0].is_default is True
    assert discovered[0].mmproj_path is None
    assert discovered[1].mmproj_path == str(models_root / "alpha-mmproj.gguf")


def test_normalize_model_selection_uses_first_discovered_model_when_blank(
    tmp_path: Path,
) -> None:
    models_root = tmp_path / "models"
    alpha_model = _write_gguf(models_root / "alpha.gguf")
    alpha_mmproj = _write_gguf(models_root / "alpha-mmproj.gguf")
    _write_gguf(models_root / "beta.gguf")

    settings = default_app_settings()
    settings.models_root = str(models_root)

    normalized = _normalize_model_selection(settings)

    assert normalized.selected_model_path == str(alpha_model)
    assert normalized.selected_mmproj_path == str(alpha_mmproj)


def test_normalize_model_selection_preserves_valid_selected_model(
    tmp_path: Path,
) -> None:
    models_root = tmp_path / "models"
    alpha_model = _write_gguf(models_root / "alpha.gguf")
    _write_gguf(models_root / "alpha-mmproj.gguf")
    beta_model = _write_gguf(models_root / "beta.gguf")

    settings = default_app_settings()
    settings.models_root = str(models_root)
    settings.selected_model_path = str(beta_model)
    settings.selected_mmproj_path = ""

    normalized = _normalize_model_selection(settings)

    assert normalized.selected_model_path == str(beta_model)
    assert normalized.selected_mmproj_path == ""
    assert normalized.selected_model_path != str(alpha_model)


def test_normalize_model_selection_corrects_invalid_saved_selection(
    tmp_path: Path,
) -> None:
    models_root = tmp_path / "models"
    alpha_model = _write_gguf(models_root / "alpha.gguf")
    alpha_mmproj = _write_gguf(models_root / "alpha-mmproj.gguf")

    settings = default_app_settings()
    settings.models_root = str(models_root)
    settings.selected_model_path = str(models_root / "missing.gguf")
    settings.selected_mmproj_path = str(models_root / "missing-mmproj.gguf")

    normalized = _normalize_model_selection(settings)

    assert normalized.selected_model_path == str(alpha_model)
    assert normalized.selected_mmproj_path == str(alpha_mmproj)


def test_normalize_model_selection_clears_selection_when_no_models_found(
    tmp_path: Path,
) -> None:
    models_root = tmp_path / "empty-models"
    models_root.mkdir(parents=True, exist_ok=True)

    settings = default_app_settings()
    settings.models_root = str(models_root)
    settings.selected_model_path = str(models_root / "stale.gguf")
    settings.selected_mmproj_path = str(models_root / "stale-mmproj.gguf")

    normalized = _normalize_model_selection(settings)

    assert normalized.selected_model_path == ""
    assert normalized.selected_mmproj_path == ""
