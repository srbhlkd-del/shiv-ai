# One-time setup for Windows PowerShell. Usage:  powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
if (-not (Test-Path .env)) { Copy-Item .env.example .env; Write-Host "Created .env - fill in your Supabase and AI keys." }
if (-not (Test-Path web\.env)) { Copy-Item web\.env.example web\.env; Write-Host "Created web\.env - fill in Supabase URL and anon key." }
python -m venv backend\.venv
& backend\.venv\Scripts\python.exe -m pip install -U pip
& backend\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
Push-Location web; npm install; Pop-Location
if (-not (Get-Command tesseract -ErrorAction SilentlyContinue)) { Write-Host "NOTE: Tesseract not found; image OCR will be unavailable. Install from https://github.com/UB-Mannheim/tesseract/wiki" }
Write-Host "Done. Backend: cd backend; .\.venv\Scripts\Activate.ps1; python run_dev.py    Website: cd web; npm run dev"
