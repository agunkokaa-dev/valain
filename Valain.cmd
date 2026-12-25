@echo off
rem Double-click this file to open Valain in the browser (P10.1). It needs neither make nor uv.
title Valain
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Valain is not set up in this folder yet. Open a terminal here and run:  uv sync --locked
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m valain.app %*
if errorlevel 1 pause
