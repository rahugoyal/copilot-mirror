#!/usr/bin/env bash
# Runs the Copilot Mirror backend server
set -euo pipefail

# Starts the Copilot Mirror backend server by setting up environment variables and launching uvicorn.

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="$REPO_ROOT/backend"
PORT="${PORT:-8000}"

if [[ ! -d "$BACKEND_DIR/.venv" ]]; then
  echo "Error: backend/.venv not found. Create it with:"
  echo "  cd backend && python3.12 -m venv .venv && source .venv/bin/activate && pip install -r requirement.txt"
  exit 1
fi

if [[ ! -f "$BACKEND_DIR/.env" ]]; then
  echo "Warning: backend/.env not found. Create backend/.env with your provider API key and model."
fi

cd "$BACKEND_DIR"
export PYTHONPATH=src
export COPILOT_MIRROR_WORKSPACE="${COPILOT_MIRROR_WORKSPACE:-$REPO_ROOT}"

echo "Starting Copilot Mirror backend on http://127.0.0.1:$PORT"
echo "Default workspace: $COPILOT_MIRROR_WORKSPACE"
exec "$BACKEND_DIR/.venv/bin/uvicorn" copilot_mirror.api.app:app --host 127.0.0.1 --port "$PORT" --reload
