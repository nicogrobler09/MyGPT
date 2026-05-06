$ErrorActionPreference = 'Stop'

Set-Location (Join-Path $PSScriptRoot '..')
& .\.venv\Scripts\python.exe -m uvicorn backend.app:app --host 127.0.0.1 --port 8008 --reload
