@echo off
REM Double-click to practise. No terminal, no paths, no remembering flags.
REM
REM Edit the two settings below to change what you practise.
REM   BARS  which bars to loop, like 2-2 or 2-3, or "all" for the whole thing
REM   TEMPO beats per minute. Slower is easier AND more accurate - the tool
REM         listens longer per note. You can also change it live with the
REM         up and down arrow keys.

set BARS=2-2
set TEMPO=60

cd /d "%~dp0"

if /I "%BARS%"=="all" (
  venv\Scripts\python.exe -u play.py --tempo %TEMPO%
) else (
  venv\Scripts\python.exe -u play.py --bars %BARS% --tempo %TEMPO%
)

REM If it closed instantly, something went wrong - this keeps the message up.
if errorlevel 1 (
  echo.
  echo Something went wrong. The message above says what.
  pause
)
