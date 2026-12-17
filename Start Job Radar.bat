@echo off
REM Double-click to start Job Radar. It opens in your browser at http://127.0.0.1:8000
cd /d "%~dp0"
uv run python -m webapp
pause
