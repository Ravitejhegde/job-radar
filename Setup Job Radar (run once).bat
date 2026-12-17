@echo off
title Job Radar setup
cd /d "%~dp0"
where uv >nul 2>nul
if errorlevel 1 (
  echo uv is not installed. Run this in PowerShell, then open this file again:
  echo   powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 ^| iex"
  pause
  exit /b 1
)
echo Installing Job Radar (first time takes a minute)...
uv sync
if errorlevel 1 ( echo uv sync failed. & pause & exit /b 1 )
uv run python -m tools.setup_windows
pause
