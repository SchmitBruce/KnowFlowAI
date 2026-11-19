@echo off
chcp 65001 >nul
title KnowFlow AI Frontend
color 0B
echo ========================================
echo   KnowFlow AI Frontend
echo ========================================
echo.
cd /d "%~dp0frontend"
echo Current directory: %CD%
echo.
if not defined REACT_APP_API_BASE_URL set REACT_APP_API_BASE_URL=http://127.0.0.1:8000
if not exist "node_modules" (
    echo node_modules not found. Installing locked dependencies...
    call npm ci
    echo.
)
echo Starting React development server...
echo Frontend: http://localhost:3000
echo API base: %REACT_APP_API_BASE_URL%
echo Press CTRL+C to stop the server.
echo.
call npm start
pause
