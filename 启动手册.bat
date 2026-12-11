@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title Java Backend Manual

where python >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python was not found. Install Python 3.10+ and enable Add to PATH.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo First run: creating an isolated environment and installing dependencies...
    python -m venv .venv
    if errorlevel 1 goto :failed

    ".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
    if errorlevel 1 goto :failed
)

if not "%MANUAL_NO_BROWSER%"=="1" (
    start "" /min ".venv\Scripts\python.exe" -c "import time, webbrowser; time.sleep(2); webbrowser.open('http://127.0.0.1:8000/')"
)

echo.
echo Manual: http://127.0.0.1:8000/
echo Documentation changes reload automatically. Press Ctrl+C to stop.
echo.

".venv\Scripts\python.exe" -m mkdocs serve -a 127.0.0.1:8000
if errorlevel 1 goto :failed

pause
exit /b 0

:failed
echo.
echo [ERROR] Startup failed. Review the messages above.
pause
exit /b 1
