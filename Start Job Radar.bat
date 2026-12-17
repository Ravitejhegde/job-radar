@echo off
title Job Radar
cd /d "%~dp0"
uv run python -m webapp
if errorlevel 1 pause
