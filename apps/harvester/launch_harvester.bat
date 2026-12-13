@echo off
setlocal
cd /d "%~dp0..\.."
echo [Galdraz Harvester v2] Checking for stale server on port 8791...
for /f "tokens=5" %%a in ('netstat -aon ^| findstr ":8791 " ^| findstr "LISTENING"') do (
    echo [Galdraz Harvester v2] Stopping stale process PID %%a on port 8791...
    taskkill /F /PID %%a >nul 2>&1
)
echo [Galdraz Harvester v2] Starting Local Harvester Web UI (Port 8791)...
start "" /b powershell -NoProfile -WindowStyle Hidden -Command "Start-Sleep -Seconds 2; Start-Process 'http://127.0.0.1:8791'"
".venv\Scripts\python.exe" -m uvicorn apps.harvester.web:app --host 127.0.0.1 --port 8791
if errorlevel 1 (
    echo [ERROR] Galdraz Harvester v2 server exited with an error.
    pause
)
