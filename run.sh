#!/usr/bin/env bash
# Start the whole EasySchool demo locally WITHOUT Docker (macOS/Linux). Ctrl+C stops everything.
set -euo pipefail
cd "$(dirname "$0")"
[ -f .env ] || { cp .env.example .env; echo "Created .env - put your own PERUN_API_KEY into it."; }

setup_venv() {
  [ -x "$1/.venv/bin/python" ] || python3 -m venv "$1/.venv"
  "$1/.venv/bin/python" -m pip install -q -r "$1/requirements.txt"
}
setup_venv simulator
setup_venv backend
[ -d frontend/node_modules ] || (cd frontend && npm install)

trap 'kill 0' EXIT
(cd simulator && .venv/bin/python -m uvicorn app.main:app --port 8100 --reload --env-file ../.env) &
(cd backend && .venv/bin/python -m uvicorn app.main:app --port 8000 --reload --env-file ../.env) &
(cd frontend && npm run dev) &
echo "App http://localhost:5173 | API http://localhost:8000/api/health | Simulator http://localhost:8100/admin/"
wait
