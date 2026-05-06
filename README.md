# MyGPT

MyGPT is a Windows-first, local-first desktop AI chat application built with a React and TypeScript frontend, a FastAPI backend, a pywebview desktop shell, and local `llama.cpp` runtime integration. It is designed to keep conversations, settings, and model execution on-device while still providing a polished chat interface with streaming responses, persisted history, and attachment workflows.

![MyGPT logo](./MyGPT_Logo.png)

## Screenshot

![MyGPT main view](./MyGPT_Main_View.png)

## What This Project Demonstrates

- Full-stack desktop application delivery using React, TypeScript, Vite, Python, FastAPI, and pywebview.
- Local model discovery and runtime configuration for `llama.cpp` without hardcoded machine-specific paths.
- Settings, conversation history, and application state persisted locally in SQLite under `.mygpt/`.
- Streaming chat responses, attachment handling, and multi-layer debugging across frontend, backend, and desktop shell boundaries.
- Native desktop setup workflows, including folder and executable pickers for first-time configuration.

## Tech Stack

- Frontend: React 19, TypeScript, Vite, Zustand, React Markdown, Lucide React
- Tooling: Node.js, npm, TypeScript compiler, Vite build pipeline
- Backend: Python, FastAPI, Uvicorn, HTTPX, Pydantic
- Desktop: pywebview
- Storage: SQLite
- Local AI runtime: `llama.cpp`

## Repository Layout

- `frontend/`: React and TypeScript UI built with Vite
- `backend/`: FastAPI app, services, schemas, and SQLite storage layer
- `desktop/`: pywebview launcher that starts the backend and loads the frontend
- `scripts/`: PowerShell launch helpers for backend, frontend, and desktop workflows
- `tests/`: smoke and targeted regression tests

## Public Repo Notes

This repository is safe to publish publicly because it does not include:

- bundled GGUF model files
- bundled `llama.cpp` executables
- user conversations or local app data
- environment secrets

Local application data is written under `.mygpt/`, which is ignored by version control.

The GitHub version also avoids hardcoded local model and runtime paths. On first run, configure your models folder and local runtime executables in the Settings screen.

## Prerequisites

- Windows with PowerShell
- Python 3.11+
- Node.js 18+
- npm
- A local `llama.cpp` runtime if you want live on-device model responses

## Quick Start

### 1. Create a virtual environment and install Python dependencies

```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Install frontend dependencies

```powershell
cd frontend
npm install
cd ..
```

### 3. Build the frontend bundle for the desktop shell

```powershell
cd frontend
npm run build
cd ..
```

### 4. Launch the desktop app

```powershell
./scripts/run_desktop.ps1
```

### 5. Complete first-run setup in Settings

Use the in-app Settings screen to configure:

- your `models_root` folder containing GGUF models
- `llama-server.exe`
- `llama-mtmd-cli.exe` if you plan to use a multimodal model

The app now includes native folder and file pickers plus validation guidance for missing paths and unavailable models.

## Development Workflow

Run the backend API only:

```powershell
./scripts/run_backend.ps1
```

Run the frontend dev server only:

```powershell
./scripts/run_frontend.ps1
```

Run the desktop shell against the Vite dev server:

```powershell
$env:MYGPT_FRONTEND_URL = 'http://127.0.0.1:5173'
./scripts/run_desktop.ps1
```

## Validation Commands

Frontend build:

```powershell
cd frontend
npm run build
```

Smoke test:

```powershell
pytest tests/integration/test_smoke.py
```

## Environment Variables

Use `.env.example` as a reference for optional local overrides.

- `MYGPT_API_HOST`: backend host for the desktop launcher and API server
- `MYGPT_API_PORT`: backend port for the desktop launcher and API server
- `MYGPT_FRONTEND_URL`: optional dev-server URL for desktop development
- `MYGPT_APP_DIR`: base directory for local application data
- `MYGPT_DB_PATH`: SQLite database path
- `MYGPT_ATTACHMENTS_DIR`: local attachment storage path
- `MYGPT_TEMP_DIR`: local temp file path

## API Surface

- `GET /health/app`
- `GET /health/runtime`
- `GET /settings`
- `PUT /settings`
- `POST /settings/reset`
- `GET /models`
- `GET /models/discover`
- `GET /conversations`
- `GET /conversations/{conversation_id}`
- `POST /chat/send`
- `POST /chat/stream`
- `POST /attachments/process`
- `GET /attachments/transcription/{job_id}`

## Current Limitations

- The audio transcription flow still uses a placeholder transcript until a production transcription engine is wired in.
- When the local `llama.cpp` runtime is unavailable, chat responses can fall back to a mock response path.
- Automated testing is present, but coverage is still light compared with a production application.
- The app is currently optimized for a Windows-first local setup.

## Portfolio Relevance

This project is a strong portfolio example for roles involving React, TypeScript, Node.js-based frontend tooling, Python APIs, local persistence, desktop integration, and end-to-end debugging across multiple layers of an application.

## License

This project is licensed under the MIT License. See the `LICENSE` file for details.
