$ErrorActionPreference = 'Stop'

Set-Location (Join-Path $PSScriptRoot '..')
& .\.venv\Scripts\python.exe .\desktop\main.py
