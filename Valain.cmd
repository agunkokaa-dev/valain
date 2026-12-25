@echo off
rem Double-click this file to open Valain in the browser (P10.1). It needs neither make nor uv.
title Valain
cd /d "%~dp0" || goto stop
if not exist ".venv\Scripts\python.exe" goto setup
".venv\Scripts\python.exe" -m valain.app %*
if errorlevel 1 goto stop
exit /b 0

:setup
echo Valain is not set up for Windows in this folder.
echo If you set it up in WSL, start it there:  make app
echo Otherwise open a terminal here and run:  uv sync --locked
:stop
pause
exit /b 1
