@echo off
REM Double-click to practise. It asks what you want to play, which part of it,
REM and how fast - no editing, no flags, no terminal.
cd /d "%~dp0"
venv\Scripts\python.exe -u play.py

REM If it closed instantly, something went wrong - this keeps the message up.
if errorlevel 1 (
  echo.
  echo Something went wrong. The message above says what.
  pause
)
