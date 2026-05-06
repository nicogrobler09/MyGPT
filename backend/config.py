"""Application defaults and environment-backed configuration models."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

APP_DIR = Path.home() / ".mygpt"
DB_PATH = APP_DIR / "mygpt.sqlite3"
ATTACHMENTS_DIR = APP_DIR / "attachments"
TEMP_DIR = APP_DIR / "temp"
MAX_CONTEXT_LENGTH = 65536
CODE_CONTEXT_FLOOR = 16384


class RuntimeSettings(BaseModel):
    """Runtime configuration passed through to the local llama.cpp server."""

    server_executable: str = ""
    multimodal_cli_executable: str = ""
    host: str = "127.0.0.1"
    port: int = 8091
    context_length: int = Field(default=4096, ge=256, le=MAX_CONTEXT_LENGTH)
    n_predict: int = 1024
    temperature: float = 0.0
    top_k: int = 1
    top_p: float = 0.1
    seed: int = -1
    repeat_penalty: float = 1.0
    presence_penalty: float = 0.0
    frequency_penalty: float = 0.0
    gpu_layers: int = -1
    batch_size: int = 512
    thread_count: int = 0
    enable_jinja: bool = True
    disable_warmup: bool = True
    persistent_server: bool = True
    stream_by_default: bool = True
    request_timeout_seconds: int = 300


class AttachmentSettings(BaseModel):
    """Limits and allowed file types for user attachments."""

    max_file_size_mb: int = 50
    max_audio_size_mb: int = 250
    allowed_image_extensions: list[str] = Field(
        default_factory=lambda: [".png", ".jpg", ".jpeg"]
    )
    allowed_audio_extensions: list[str] = Field(
        default_factory=lambda: [".wav", ".mp3", ".m4a", ".flac"]
    )
    allowed_text_extensions: list[str] = Field(
        default_factory=lambda: [".txt", ".md", ".json", ".csv", ".py", ".pdf"]
    )


class RetrievalSettings(BaseModel):
    """Configuration for optional web retrieval support."""

    enabled_by_default: bool = False
    provider: str | None = None
    max_results: int = 5
    timeout_seconds: int = 15


class PromptSettings(BaseModel):
    """Defaults that shape assistant behavior and visible reasoning."""

    system_prompt: str = (
        "You are MyGPT, a local-first desktop AI assistant. Be helpful, clear, and concise. "
        "Never reveal hidden chain-of-thought. If thinking mode is enabled, provide only a short visible reasoning summary."
    )
    thinking_default: str = "thinking"


class UiSettings(BaseModel):
    """Client-side interaction defaults stored with the app settings."""

    enter_sends_message: bool = False


class AppSettings(BaseModel):
    """Top-level persisted settings for the desktop application."""

    app_name: str = "MyGPT"
    models_root: str = r"C:\llama\models"
    selected_model_path: str = ""
    selected_mmproj_path: str = ""
    runtime: RuntimeSettings = Field(default_factory=RuntimeSettings)
    attachments: AttachmentSettings = Field(default_factory=AttachmentSettings)
    retrieval: RetrievalSettings = Field(default_factory=RetrievalSettings)
    prompt: PromptSettings = Field(default_factory=PromptSettings)
    ui: UiSettings = Field(default_factory=UiSettings)


class EnvironmentSettings(BaseSettings):
    """Environment-driven paths and ports used by the local application."""

    model_config = SettingsConfigDict(env_prefix="MYGPT_", env_nested_delimiter="__")

    api_host: str = "127.0.0.1"
    api_port: int = 8008
    app_dir: Path = APP_DIR
    db_path: Path = DB_PATH
    attachments_dir: Path = ATTACHMENTS_DIR
    temp_dir: Path = TEMP_DIR


@lru_cache(maxsize=1)
def get_environment_settings() -> EnvironmentSettings:
    """Load and materialize environment-backed paths used by the app."""

    settings = EnvironmentSettings()
    settings.app_dir.mkdir(parents=True, exist_ok=True)
    settings.attachments_dir.mkdir(parents=True, exist_ok=True)
    settings.temp_dir.mkdir(parents=True, exist_ok=True)
    return settings


def default_app_settings() -> AppSettings:
    """Return a fresh copy of the built-in application defaults."""

    return AppSettings()
