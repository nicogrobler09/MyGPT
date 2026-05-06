"""Lifecycle and health management for the local llama.cpp runtime."""

from __future__ import annotations

import asyncio
import json
import shlex
from asyncio.subprocess import Process
from collections import deque
from collections.abc import AsyncIterator
from contextlib import suppress
from pathlib import Path

import httpx

from backend.config import AppSettings
from backend.schemas.chat import HealthState, RuntimeFailure, RuntimeHealth


class RuntimeManager:
    """Manage the lifecycle and health of the local llama.cpp server process."""

    def __init__(self) -> None:
        self._process: Process | None = None
        self._lock = asyncio.Lock()
        self._launch_signature: tuple[str, str | None, int, str, int] | None = None
        self._stdout_tail: deque[str] = deque(maxlen=80)
        self._stderr_tail: deque[str] = deque(maxlen=160)
        self._stdout_task: asyncio.Task[None] | None = None
        self._stderr_task: asyncio.Task[None] | None = None
        self._last_failure: RuntimeFailure | None = None
        self._last_failure_signature: tuple[str, int | None, str] | None = None

    async def ensure_started(self, settings: AppSettings) -> None:
        """Start or restart the runtime when the desired launch signature changes."""

        async with self._lock:
            if (
                not settings.selected_model_path
                or not settings.runtime.server_executable
            ):
                return

            desired_signature = self._build_launch_signature(settings)

            if self._process and self._process.returncode is None:
                if self._launch_signature == desired_signature:
                    if await self._check_server(settings):
                        return
                await self._stop_locked()

            executable = Path(settings.runtime.server_executable)
            if not executable.is_file():
                return

            self._stdout_tail.clear()
            self._stderr_tail.clear()

            args = [
                str(executable),
                "--host",
                settings.runtime.host,
                "--port",
                str(settings.runtime.port),
                "--model",
                settings.selected_model_path,
                "--ctx-size",
                str(settings.runtime.context_length),
            ]
            if settings.selected_mmproj_path:
                args.extend(["--mmproj", settings.selected_mmproj_path])
            if settings.runtime.enable_jinja:
                args.append("--jinja")
            if settings.runtime.disable_warmup:
                args.append("--no-warmup")
            if settings.runtime.gpu_layers >= 0:
                args.extend(["--gpu-layers", str(settings.runtime.gpu_layers)])
            if settings.runtime.thread_count > 0:
                args.extend(["--threads", str(settings.runtime.thread_count)])
            if settings.runtime.batch_size > 0:
                args.extend(["--batch-size", str(settings.runtime.batch_size)])

            self._process = await asyncio.create_subprocess_exec(
                *args,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            self._start_log_tasks()
            self._launch_signature = desired_signature
            await self._wait_for_server_ready(settings)

    async def stop(self) -> None:
        """Stop the managed runtime process if it is still running."""

        async with self._lock:
            await self._stop_locked()

    async def health(self, settings: AppSettings) -> RuntimeHealth:
        """Return the current runtime health, reachability, and last failure."""

        self._update_failure_from_process_exit()
        process_running = self._process is not None and self._process.returncode is None
        reachable = await self._check_server(settings)
        if reachable:
            state = HealthState(status="ready", detail="llama.cpp server is ready")
        elif process_running:
            state = HealthState(
                status="degraded",
                detail=(
                    self._last_failure.summary
                    if self._last_failure is not None
                    else "llama.cpp process is running but health probe failed"
                ),
            )
        else:
            state = HealthState(
                status="offline",
                detail=(
                    self._last_failure.summary
                    if self._last_failure is not None
                    else "llama.cpp server is not running"
                ),
            )
        return RuntimeHealth(
            state=state,
            process_running=process_running,
            reachable=reachable,
            selected_model_path=settings.selected_model_path,
            selected_mmproj_path=settings.selected_mmproj_path,
            last_failure=self._last_failure,
        )

    async def proxy_chat_stream(
        self, settings: AppSettings, payload: dict
    ) -> httpx.Response | None:
        """Send a non-streaming chat completion request to the runtime."""

        url = f"http://{settings.runtime.host}:{settings.runtime.port}/v1/chat/completions"
        timeout = httpx.Timeout(settings.runtime.request_timeout_seconds)
        async with httpx.AsyncClient(timeout=timeout) as client:
            try:
                return await client.post(url, json=payload)
            except httpx.TimeoutException:
                self._record_failure(
                    kind="timeout",
                    summary="Runtime timeout",
                    detail=self._with_stderr_excerpt(
                        "The llama.cpp request timed out before a reply was returned."
                    ),
                )
                return None
            except httpx.HTTPError:
                self._update_failure_from_process_exit()
                return None

    async def stream_chat_chunks(
        self, settings: AppSettings, payload: dict
    ) -> AsyncIterator[dict]:
        """Yield decoded SSE JSON chunks from the runtime chat endpoint."""

        url = f"http://{settings.runtime.host}:{settings.runtime.port}/v1/chat/completions"
        timeout = httpx.Timeout(settings.runtime.request_timeout_seconds, connect=10.0)
        async with httpx.AsyncClient(timeout=timeout) as client:
            try:
                async with client.stream("POST", url, json=payload) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if not line.startswith("data: "):
                            continue

                        data = line[6:].strip()
                        if not data or data == "[DONE]":
                            break

                        yield json.loads(data)
            except httpx.TimeoutException as error:
                self._record_failure(
                    kind="timeout",
                    summary="Runtime timeout",
                    detail=self._with_stderr_excerpt(
                        "The llama.cpp streaming request timed out before completion."
                    ),
                )
                raise error
            except httpx.HTTPError as error:
                self._update_failure_from_process_exit()
                raise error

    async def _check_server(self, settings: AppSettings) -> bool:
        """Probe the runtime health endpoint and return whether it responds."""

        url = f"http://{settings.runtime.host}:{settings.runtime.port}/health"
        async with httpx.AsyncClient(timeout=1.5) as client:
            try:
                response = await client.get(url)
                return response.status_code < 400
            except httpx.HTTPError:
                return False

    async def _stop_locked(self) -> None:
        """Stop the runtime while the caller already holds the lifecycle lock."""

        if not self._process or self._process.returncode is not None:
            await self._stop_log_tasks()
            self._process = None
            self._launch_signature = None
            return

        self._process.terminate()
        await self._process.wait()
        await self._stop_log_tasks()
        self._process = None
        self._launch_signature = None

    async def _wait_for_server_ready(
        self, settings: AppSettings, timeout_seconds: float = 20.0
    ) -> None:
        """Wait for the runtime health probe to succeed or record a startup failure."""

        deadline = asyncio.get_running_loop().time() + timeout_seconds
        while asyncio.get_running_loop().time() < deadline:
            if self._process is not None and self._process.returncode is not None:
                self._update_failure_from_process_exit()
                self._process = None
                self._launch_signature = None
                return

            if await self._check_server(settings):
                return

            await asyncio.sleep(0.25)

        self._record_failure(
            kind="timeout",
            summary="Runtime timeout",
            detail=self._with_stderr_excerpt(
                "The llama.cpp server did not become healthy before the startup timeout expired."
            ),
        )
        await self._stop_locked()

    @staticmethod
    def _build_launch_signature(
        settings: AppSettings,
    ) -> tuple[str, str | None, int, str, int]:
        """Build the subset of settings that requires a runtime restart when changed."""

        return (
            settings.selected_model_path,
            settings.selected_mmproj_path,
            settings.runtime.context_length,
            settings.runtime.host,
            settings.runtime.port,
        )

    def _start_log_tasks(self) -> None:
        """Begin draining runtime stdout and stderr into rolling buffers."""

        if self._process is None:
            return

        if self._process.stdout is not None:
            self._stdout_task = asyncio.create_task(
                self._drain_stream(self._process.stdout, self._stdout_tail)
            )
        if self._process.stderr is not None:
            self._stderr_task = asyncio.create_task(
                self._drain_stream(self._process.stderr, self._stderr_tail)
            )

    async def _stop_log_tasks(self) -> None:
        """Cancel any active log-drain tasks."""

        tasks = [task for task in (self._stdout_task, self._stderr_task) if task]
        self._stdout_task = None
        self._stderr_task = None
        for task in tasks:
            task.cancel()
        for task in tasks:
            with suppress(asyncio.CancelledError):
                await task

    async def _drain_stream(
        self, stream: asyncio.StreamReader, sink: deque[str]
    ) -> None:
        """Read one process stream line-by-line into a bounded sink."""

        while True:
            chunk = await stream.readline()
            if not chunk:
                break
            sink.append(chunk.decode("utf-8", errors="replace").rstrip())

    def _update_failure_from_process_exit(self) -> None:
        """Translate a finished runtime process into a user-facing failure record."""

        if self._process is None or self._process.returncode is None:
            return

        exit_code = self._process.returncode
        stderr_excerpt = self._tail_text(self._stderr_tail)
        if self._looks_like_resource_issue(stderr_excerpt):
            self._record_failure(
                kind="resource-issue",
                summary="Runtime resource issue",
                detail=self._with_stderr_excerpt(
                    "The llama.cpp process stopped and stderr suggests a memory or resource exhaustion problem."
                ),
                exit_code=exit_code,
            )
            return

        self._record_failure(
            kind="process-exit",
            summary=(
                f"Runtime process exited (code {exit_code})"
                if exit_code is not None
                else "Runtime process exited"
            ),
            detail=self._with_stderr_excerpt(
                "The llama.cpp process exited unexpectedly."
            ),
            exit_code=exit_code,
        )

    @staticmethod
    def _looks_like_resource_issue(stderr_excerpt: str) -> bool:
        """Heuristically detect memory or resource exhaustion from stderr."""

        text = stderr_excerpt.lower()
        resource_markers = [
            "out of memory",
            "not enough memory",
            "failed to allocate",
            "allocation failed",
            "cuda out of memory",
            "bad_alloc",
            "vk_error_out_of_device_memory",
            "resource exhausted",
        ]
        return any(marker in text for marker in resource_markers)

    def _with_stderr_excerpt(self, prefix: str) -> str:
        """Append the recent stderr tail to a user-facing failure message."""

        stderr_excerpt = self._tail_text(self._stderr_tail)
        if not stderr_excerpt:
            return prefix
        return f"{prefix}\n\nRecent runtime stderr:\n{stderr_excerpt}"

    @staticmethod
    def _tail_text(sink: deque[str], max_lines: int = 12) -> str:
        """Return the most recent lines captured from a process stream."""

        return "\n".join(list(sink)[-max_lines:]).strip()

    def _record_failure(
        self,
        *,
        kind: str,
        summary: str,
        detail: str,
        exit_code: int | None = None,
    ) -> None:
        """Store the latest distinct runtime failure summary."""

        signature = (kind, exit_code, detail)
        if self._last_failure_signature == signature:
            return
        self._last_failure = RuntimeFailure(
            kind=kind,
            summary=summary,
            detail=detail,
            exit_code=exit_code,
        )
        self._last_failure_signature = signature

    @staticmethod
    def render_command_preview(settings: AppSettings) -> str:
        """Render a human-readable preview of the runtime launch command."""

        if not settings.runtime.server_executable:
            return "<runtime executable not configured>"

        parts = [
            settings.runtime.server_executable,
            "--host",
            settings.runtime.host,
            "--port",
            str(settings.runtime.port),
            "--model",
            settings.selected_model_path or "<no model selected>",
        ]
        return shlex.join(parts)
