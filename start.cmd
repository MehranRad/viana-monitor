@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
  echo ERROR: .venv not found. See the Installation section in README.md.
  exit /b 1
)
if not exist logs mkdir logs
start "" ".venv\Scripts\pythonw.exe" main.py
timeout /t 3 >nul
echo Live log below. Ctrl+C closes this view only, the monitor keeps running.
echo To stop the monitor run: .\stop.cmd
powershell -NoProfile -Command "Get-Content logs\viana.log -Tail 10 -Wait -Encoding UTF8"
