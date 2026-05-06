"""Desktop launcher for the MyGPT backend and pywebview shell."""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Sequence

import httpx
import webview

ROOT = Path(__file__).resolve().parent.parent
BACKEND_HOST = os.getenv("MYGPT_API_HOST", "127.0.0.1")
BACKEND_PORT = int(os.getenv("MYGPT_API_PORT", "8008"))
FRONTEND_DEV_URL = os.getenv("MYGPT_FRONTEND_URL")
FRONTEND_DIST = ROOT / "frontend" / "dist" / "index.html"
BACKEND_PID_FILE = ROOT / ".mygpt-backend.pid"


class DesktopBridge:
    """Expose native desktop dialogs to the frontend through pywebview."""

    def __init__(self) -> None:
        self._window: webview.Window | None = None

    def attach_window(self, window: webview.Window) -> None:
        """Attach the active pywebview window after creation."""

        self._window = window

    def pick_models_folder(self, current_path: str = "") -> str | None:
        """Open a native folder picker for the models root."""

        return self._pick_path(webview.FOLDER_DIALOG, current_path)

    def pick_runtime_executable(self, current_path: str = "") -> str | None:
        """Open a native file picker for the llama-server executable."""

        return self._pick_path(
            webview.OPEN_DIALOG,
            current_path,
            file_types=("Executable files (*.exe)", "All files (*.*)"),
        )

    def pick_multimodal_executable(self, current_path: str = "") -> str | None:
        """Open a native file picker for the multimodal helper executable."""

        return self._pick_path(
            webview.OPEN_DIALOG,
            current_path,
            file_types=("Executable files (*.exe)", "All files (*.*)"),
        )

    def _pick_path(
        self,
        dialog_type: int,
        current_path: str,
        *,
        file_types: Sequence[str] = (),
    ) -> str | None:
        """Open a native dialog and return the first selected path if any."""

        if self._window is None:
            return None

        result = self._window.create_file_dialog(
            dialog_type=dialog_type,
            directory=self._resolve_dialog_directory(current_path),
            file_types=file_types,
        )
        if not result:
            return None
        return str(result[0])

    @staticmethod
    def _resolve_dialog_directory(current_path: str) -> str:
        """Pick a sensible starting directory for a native picker dialog."""

        if not current_path:
            return str(Path.home())

        candidate = Path(current_path).expanduser()
        if candidate.exists():
            return str(candidate if candidate.is_dir() else candidate.parent)

        if candidate.suffix:
            return str(candidate.parent)
        return str(candidate)


def stop_existing_backend() -> None:
    """Stop a previously launched backend process recorded in the PID file."""

    if not BACKEND_PID_FILE.exists():
        return

    try:
        backend_pid = int(BACKEND_PID_FILE.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        BACKEND_PID_FILE.unlink(missing_ok=True)
        return

    try:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/PID", str(backend_pid), "/T", "/F"],
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        else:
            os.kill(backend_pid, 15)
    except OSError:
        pass
    finally:
        BACKEND_PID_FILE.unlink(missing_ok=True)


def wait_for_backend(
    backend_process: subprocess.Popen[str], timeout_seconds: int = 20
) -> None:
    """Wait until the backend health endpoint responds or the process exits."""

    deadline = time.time() + timeout_seconds
    url = f"http://{BACKEND_HOST}:{BACKEND_PORT}/health/app"
    while time.time() < deadline:
        if backend_process.poll() is not None:
            raise RuntimeError(
                "Backend exited before it became ready. Close any existing MyGPT backend using this port and try again."
            )
        try:
            response = httpx.get(url, timeout=1.5)
            if response.status_code < 400:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.25)
    raise RuntimeError("Backend did not become ready before timeout.")


def start_backend() -> subprocess.Popen[str]:
    """Launch the FastAPI backend with the current Python interpreter."""

    stop_existing_backend()
    python_executable = sys.executable
    command = [
        python_executable,
        "-m",
        "uvicorn",
        "backend.app:app",
        "--host",
        BACKEND_HOST,
        "--port",
        str(BACKEND_PORT),
    ]
    process = subprocess.Popen(command, cwd=ROOT, text=True)
    BACKEND_PID_FILE.write_text(str(process.pid), encoding="utf-8")
    return process


def resolve_frontend_url() -> str:
    """Resolve the frontend URL from the dev server override or built bundle."""

    if FRONTEND_DEV_URL:
        return FRONTEND_DEV_URL
    if FRONTEND_DIST.exists():
        return FRONTEND_DIST.as_uri()
    raise RuntimeError(
        "Frontend bundle is missing. Build the Vite app or set MYGPT_FRONTEND_URL."
    )


def main() -> None:
    """Start the backend, open the desktop shell, and clean up on exit."""

    backend_process = start_backend()
    desktop_bridge = DesktopBridge()
    try:
        wait_for_backend(backend_process)
        window = webview.create_window(
            "MyGPT",
            url=resolve_frontend_url(),
            js_api=desktop_bridge,
            min_size=(1100, 760),
            width=1440,
            height=920,
            text_select=True,
        )
        desktop_bridge.attach_window(window)
        webview.start()
        window.destroy()
    finally:
        if backend_process.poll() is None:
            backend_process.terminate()
            backend_process.wait(timeout=10)
        BACKEND_PID_FILE.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
