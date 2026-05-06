"""Utilities for discovering local GGUF models and projector files."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(slots=True)
class DiscoveredModel:
    """Metadata for one GGUF model discovered on disk."""

    model_path: str
    model_name: str
    size_bytes: int
    mmproj_path: str | None
    is_default: bool
    modality: str


class ModelDiscoveryService:
    """Locate model files and related multimodal projector files on disk."""

    def models_root_exists(self, models_root: str) -> bool:
        """Return whether the configured models root exists and is a directory."""

        root = Path(models_root)
        return root.exists() and root.is_dir()

    def discover(
        self, models_root: str, selected_model_path: str | None = None
    ) -> list[DiscoveredModel]:
        """Recursively discover GGUF model files under the configured root."""

        root = Path(models_root)
        if not root.exists():
            return []

        selected_path = Path(selected_model_path) if selected_model_path else None
        discovered: list[DiscoveredModel] = []
        for model_file in sorted(root.rglob("*.gguf")):
            if "mmproj" in model_file.name.lower():
                continue
            mmproj = self._find_mmproj_for_model(model_file)
            discovered.append(
                DiscoveredModel(
                    model_path=str(model_file),
                    model_name=model_file.name,
                    size_bytes=model_file.stat().st_size,
                    mmproj_path=str(mmproj) if mmproj else None,
                    is_default=selected_path is not None
                    and model_file == selected_path,
                    modality="vision" if mmproj else "text",
                )
            )

        discovered.sort(key=lambda item: (not item.is_default, item.model_name.lower()))
        return discovered

    def _find_mmproj_for_model(self, model_file: Path) -> Path | None:
        """Pick a matching mmproj file for a model when one is available."""

        candidates = list(model_file.parent.glob("*mmproj*.gguf"))
        model_family = self._canonical_model_family(model_file.stem)
        for candidate in sorted(candidates):
            candidate_family = self._canonical_model_family(candidate.stem)
            if candidate_family == model_family:
                return candidate
        return None

    @staticmethod
    def _canonical_model_family(stem: str) -> str:
        """Reduce model and projector stems to a comparable family identifier."""

        normalized = stem.lower().replace("_", "-").replace(".", "-")
        normalized = re.sub(r"^mmproj-", "", normalized)
        normalized = re.sub(r"-mmproj$", "", normalized)
        normalized = re.sub(r"-(q\d[\w-]*|bf16|f16|fp16|fp32)$", "", normalized)
        normalized = re.sub(r"-{2,}", "-", normalized)
        return normalized.strip("-")
