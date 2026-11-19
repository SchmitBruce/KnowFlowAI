@echo off
chcp 65001 >nul
title KnowFlow AI Backend Server
color 0A
echo ========================================
echo   KnowFlow AI Backend Server
echo ========================================
echo.
cd /d "%~dp0backend"
echo Current directory: %CD%
echo.
if not exist ".env" (
    echo WARNING: backend\.env was not found.
    echo Copy backend\.env.example to backend\.env before configuring provider keys.
    echo.
)
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
set PYTHON=..\.venv\Scripts\python.exe
if not exist "%PYTHON%" set PYTHON=python
echo Starting FastAPI with backend configuration...
echo Press CTRL+C to stop the server.
echo.
"%PYTHON%" -m app.main
pause
