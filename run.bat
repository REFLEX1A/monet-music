@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Monet Music

if "%PORT%"=="" set PORT=8000

where python >nul 2>nul
if errorlevel 1 (
  echo [ERROR] python not found. Please install Python 3.10+ and check "Add Python to PATH".
  pause
  exit /b 1
)

echo Starting Monet Music, browser will open http://127.0.0.1:%PORT% when ready ...
echo Keep this window open; close it or press Ctrl+C to stop the server.

rem 等健康检查返回 200 再打开浏览器，避免先弹出 ERR_CONNECTION_REFUSED
start "" /b powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -Command "for($i=0;$i -lt 60;$i++){try{Invoke-WebRequest -UseBasicParsing -TimeoutSec 1 'http://127.0.0.1:%PORT%/api/health' | Out-Null; Start-Process 'http://127.0.0.1:%PORT%/'; exit}catch{Start-Sleep -Milliseconds 500}}"

python -m uvicorn app.main:app --host 127.0.0.1 --port %PORT%
echo.
echo Server stopped. If there are errors above, screenshot this window.
pause
