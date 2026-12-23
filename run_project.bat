@echo off
setlocal
cd /d "%~dp0"
title Intelligent Thermal Comfort Control

where python >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Python was not found on PATH. Install Python 3.10 or newer, reopen the terminal and try again.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo [1/3] Creating the virtual environment in .venv ...
  python -m venv .venv
  if errorlevel 1 (
    echo [ERROR] Could not create the virtual environment.
    pause
    exit /b 1
  )
) else (
  echo [1/3] Virtual environment .venv already exists.
)

".venv\Scripts\python.exe" -c "import fastapi, uvicorn, pydantic, pytest, httpx, matplotlib" >nul 2>nul
if errorlevel 1 (
  echo [2/3] Installing Python dependencies from backend\requirements.txt ...
  ".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r backend\requirements.txt
  if errorlevel 1 (
    echo [ERROR] Dependency installation failed. Check your internet connection and try again.
    pause
    exit /b 1
  )
) else (
  echo [2/3] Python dependencies are already installed.
)

echo [3/3] Starting the backend at http://127.0.0.1:8000 ...
echo.
echo   Dashboard : http://127.0.0.1:8000/
echo   Swagger   : http://127.0.0.1:8000/docs
echo   ReDoc     : http://127.0.0.1:8000/redoc
echo   Health    : http://127.0.0.1:8000/api/health
echo.
echo The browser opens automatically after two seconds. Press Ctrl+C to stop the server.
echo.

start "" powershell -NoProfile -WindowStyle Hidden -Command "Start-Sleep -Seconds 2; Start-Process 'http://127.0.0.1:8000/'"
".venv\Scripts\python.exe" -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
if errorlevel 1 (
  echo.
  echo [ERROR] The server stopped unexpectedly. Is port 8000 already in use by another program?
  pause
)
endlocal
