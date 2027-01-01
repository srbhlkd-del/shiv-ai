# Runs every automated check that works without external accounts (Windows PowerShell).
$ErrorActionPreference = "Stop"; Set-Location (Join-Path $PSScriptRoot "..")
Push-Location backend; & .\.venv\Scripts\python.exe -m pytest -q; & .\.venv\Scripts\ruff.exe check --select E9,F,B --ignore F401,F403,F405,F841,E731,B008,B904,B007,B023,B017 .; Pop-Location
Push-Location web; npx tsc --noEmit; npx vitest run; npm run build; Pop-Location
Write-Host "SQL/RLS tests need PostgreSQL + pgvector: see supabase\README.md"
