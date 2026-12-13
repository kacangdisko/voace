@echo off
rem Start Voace and open it in the browser. Double-click this file.
cd /d "%~dp0"
set VOACE_OPEN_BROWSER=http://localhost:8000
echo Voace is starting. Keep this window open while you use it; close it to stop.
.venv\Scripts\python.exe -m uvicorn app.server:app --port 8000
pause
