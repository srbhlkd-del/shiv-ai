#!/usr/bin/env bash
# Runs every automated check that works without external accounts.
set -euo pipefail; cd "$(dirname "$0")/.."
(cd backend && .venv/bin/python -m pytest -q)
(cd backend && .venv/bin/ruff check --select E9,F,B --ignore F401,F403,F405,F841,E731,B008,B904,B007,B023,B017 . && .venv/bin/bandit -q -r . -x ./tests -ll)
(cd web && npx tsc --noEmit && npx vitest run && npm run build)
echo "SQL/RLS tests need PostgreSQL + pgvector: see supabase/README.md"
