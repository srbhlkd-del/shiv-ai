#!/usr/bin/env bash
# One-time setup for Linux/macOS. Usage: bash scripts/setup.sh
set -euo pipefail
cd "$(dirname "$0")/.."
[ -f .env ] || { cp .env.example .env; echo "Created .env - fill in your Supabase and AI keys."; }
[ -f web/.env ] || { cp web/.env.example web/.env; echo "Created web/.env - fill in Supabase URL and anon key."; }
python3 -m venv backend/.venv
backend/.venv/bin/pip install -U pip
backend/.venv/bin/pip install -r backend/requirements-dev.txt
(cd web && npm install)
command -v tesseract >/dev/null || echo "NOTE: Tesseract is not installed; image OCR will be unavailable (sudo apt install tesseract-ocr | brew install tesseract)."
echo "Done. Backend: cd backend && source .venv/bin/activate && python run_dev.py    Website: cd web && npm run dev"
