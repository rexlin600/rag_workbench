@echo off
chcp 65001 >nul 2>&1

setlocal enabledelayedexpansion

echo "=========================================="
echo "RAG Workbench Service Startup"
echo "=========================================="
echo ""

set "SCRIPT_DIR=%~dp0"
pushd "%SCRIPT_DIR%..\.."
set "PROJECT_ROOT=%CD%"
popd

echo "[INFO] Project Root: %PROJECT_ROOT%"
cd /d "%PROJECT_ROOT%"

set "API_PID_FILE=%SCRIPT_DIR%.api.pid"
set "WEB_PID_FILE=%SCRIPT_DIR%.web.pid"

if exist "%API_PID_FILE%" (
    set /p API_PID=<"%API_PID_FILE%"
    tasklist /FI "PID eq !API_PID!" 2>nul | find "!API_PID!" >nul
    if !errorlevel! equ 0 (
        echo "[WARN] API service already running (PID: !API_PID!)"
        echo "       Run stop.bat to restart"
        pause
        exit /b 1
    ) else (
        del "%API_PID_FILE%" 2>nul
    )
)

if exist "%WEB_PID_FILE%" (
    set /p WEB_PID=<"%WEB_PID_FILE%"
    tasklist /FI "PID eq !WEB_PID!" 2>nul | find "!WEB_PID!" >nul
    if !errorlevel! equ 0 (
        echo "[WARN] Web service already running (PID: !WEB_PID!)"
        echo "       Run stop.bat to restart"
        pause
        exit /b 1
    ) else (
        del "%WEB_PID_FILE%" 2>nul
    )
)

echo ""
echo "=========================================="
echo "[START] Starting API Service"
echo "=========================================="

if not exist "%PROJECT_ROOT%\api\.env" (
    echo "[WARN] api/.env not found, copying from .env.example..."
    if exist "%PROJECT_ROOT%\api\.env.example" (
        copy "%PROJECT_ROOT%\api\.env.example" "%PROJECT_ROOT%\api\.env" >nul
        echo "[SUCCESS] api/.env created, please edit and run again"
        pause
        exit /b 1
    ) else (
        echo "[ERROR] api/.env.example not found"
        pause
        exit /b 1
    )
)

echo "[INFO] Changing to API directory"
cd /d "%PROJECT_ROOT%\api"

echo "[INFO] Starting API service on port 4000..."
start "RAG-API" /MIN cmd /C "uv run uvicorn src.main:app --host 0.0.0.0 --port 4000 --reload"

echo "[WAIT] Waiting for API service ready (port 4000)..."
set /a API_WAIT_COUNT=0
:wait_api
set /a API_WAIT_COUNT+=1
if !API_WAIT_COUNT! gtr 60 (
    echo "[ERROR] API service startup timeout"
    pause
    exit /b 1
)
timeout /t 1 /nobreak >nul 2>&1
netstat -ano | findstr :4000 | findstr LISTENING >nul 2>&1
if !errorlevel! equ 0 goto :api_ready
goto :wait_api

:api_ready
for /f "tokens=5" %%a in ('netstat -ano ^| findstr :4000 ^| findstr LISTENING') do (
    set API_PID=%%a
    goto :found_api
)
:found_api
if defined API_PID (
    echo !API_PID! > "%API_PID_FILE%"
    echo "[SUCCESS] API service started"
    echo "         PID: !API_PID!"
    echo "         URL: http://localhost:4000/docs"
) else (
    echo "[ERROR] API service failed to start"
    pause
    exit /b 1
)

echo ""
echo "=========================================="
echo "[START] Starting Web Service"
echo "=========================================="
echo "[INFO] Changing to Web directory"
cd /d "%PROJECT_ROOT%\web"

echo "[INFO] Starting Web service on port 5173..."
start "RAG-WEB" /MIN cmd /C "npm run dev"

echo "[WAIT] Waiting for Web service ready (port 5173)..."
set /a WEB_WAIT_COUNT=0
:wait_web
set /a WEB_WAIT_COUNT+=1
if !WEB_WAIT_COUNT! gtr 30 (
    echo "[ERROR] Web service startup timeout"
    pause
    exit /b 1
)
timeout /t 1 /nobreak >nul 2>&1
netstat -ano | findstr :5173 | findstr LISTENING >nul 2>&1
if !errorlevel! equ 0 goto :web_ready
goto :wait_web

:web_ready
for /f "tokens=5" %%a in ('netstat -ano ^| findstr :5173 ^| findstr LISTENING') do (
    set WEB_PID=%%a
    goto :found_web
)
:found_web
if defined WEB_PID (
    echo !WEB_PID! > "%WEB_PID_FILE%"
    echo "[SUCCESS] Web service started"
    echo "         PID: !WEB_PID!"
    echo "         URL: http://localhost:5173"
) else (
    echo "[ERROR] Web service failed to start"
    pause
    exit /b 1
)

echo ""
echo "=========================================="
echo "[SUCCESS] All Services Started"
echo "=========================================="
echo ""
echo "Service URLs:"
echo "  API: http://localhost:4000/docs"
echo "  Web: http://localhost:5173"
echo ""
echo "To stop: run stop.bat"
echo ""

endlocal
