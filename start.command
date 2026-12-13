#!/usr/bin/env bash
# Start Voace and open it in the browser. Double-click in Finder, or run ./start.command
cd "$(dirname "$0")"
export VOACE_OPEN_BROWSER="http://localhost:8000"
echo "Voace is starting. Keep this window open while you use it; close it to stop."
exec .venv/bin/python -m uvicorn app.server:app --port 8000
