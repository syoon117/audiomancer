@echo off
REM Double-click to see how practice is going - across passes and across days.
cd /d "%~dp0"
venv\Scripts\python.exe -u progress.py
echo.
pause
