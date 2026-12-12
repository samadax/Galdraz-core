@echo off
setlocal
cd /d "%~dp0..\.."
echo [Galdraz Triage v3] Checking for stale server on port 8790...
for /f "tokens=5" %%a in ('netstat -aon ^| findstr ":8790 " ^| findstr "LISTENING"') do (
    echo [Galdraz Triage v3] Stopping stale process PID %%a on port 8790...
    taskkill /F /PID %%a >nul 2>&1
)
echo [Galdraz Triage v3] Starting FastAPI v3 server (Branching Tree - OMG BPMN 2.0.2 - GOFE.exe Feeder)...
start "" /b powershell -NoProfile -WindowStyle Hidden -Command "Start-Sleep -Seconds 2; Start-Process 'http://127.0.0.1:8790'"
".venv\Scripts\python.exe" -m uvicorn apps.triage_v3.triage_app:app --host 127.0.0.1 --port 8790
if errorlevel 1 (
    echo [ERROR] Galdraz Triage v3 server exited with an error.
    pause
)
