@echo off
chcp 65001 >nul 2>&1

setlocal enabledelayedexpansion

echo "=========================================="
echo "RAG Workbench Service Stop"
echo "=========================================="
echo ""

set "SCRIPT_DIR=%~dp0"
pushd "%SCRIPT_DIR%..\.."
set "PROJECT_ROOT=%CD%"
popd

echo "[INFO] Project Root: %PROJECT_ROOT%"
echo ""

set "API_PID_FILE=%SCRIPT_DIR%.api.pid"
set "WEB_PID_FILE=%SCRIPT_DIR%.web.pid"

if exist "%API_PID_FILE%" (
    set /p API_PID=<"%API_PID_FILE%"
    tasklist /FI "PID eq !API_PID!" 2>nul | find "!API_PID!" >nul
    if !errorlevel! equ 0 (
        echo "[STOP] Stopping API service (PID: !API_PID!)..."
        taskkill /PID !API_PID! /F >nul 2>nul
        timeout /t 1 /nobreak >nul
        del "%API_PID_FILE%" 2>nul
        echo "[SUCCESS] API service stopped"
    ) else (
        echo "[WARN] API service not running"
        del "%API_PID_FILE%" 2>nul
    )
) else (
    echo "[WARN] API service PID file not found"
    for /f "tokens=5" %%a in ('netstat -ano ^| findstr :4000 ^| findstr LISTENING') do (
        set API_PID=%%a
        goto :kill_api
    )
    :kill_api
    if defined API_PID (
        echo "[STOP] Found process on port 4000 (PID: !API_PID!), stopping..."
        taskkill /PID !API_PID! /F >nul 2>nul
        timeout /t 1 /nobreak >nul
        echo "[SUCCESS] API service stopped"
    )
)

if exist "%WEB_PID_FILE%" (
    set /p WEB_PID=<"%WEB_PID_FILE%"
    tasklist /FI "PID eq !WEB_PID!" 2>nul | find "!WEB_PID!" >nul
    if !errorlevel! equ 0 (
        echo "[STOP] Stopping Web service (PID: !WEB_PID!)..."
        taskkill /PID !WEB_PID! /F >nul 2>nul
        timeout /t 1 /nobreak >nul
        del "%WEB_PID_FILE%" 2>nul
        echo "[SUCCESS] Web service stopped"
    ) else (
        echo "[WARN] Web service not running"
        del "%WEB_PID_FILE%" 2>nul
    )
) else (
    echo "[WARN] Web service PID file not found"
    for /f "tokens=5" %%a in ('netstat -ano ^| findstr :5173 ^| findstr LISTENING') do (
        set WEB_PID=%%a
        goto :kill_web
    )
    :kill_web
    if defined WEB_PID (
        echo "[STOP] Found process on port 5173 (PID: !WEB_PID!), stopping..."
        taskkill /PID !WEB_PID! /F >nul 2>nul
        timeout /t 1 /nobreak >nul
        echo "[SUCCESS] Web service stopped"
    )
)

echo ""
echo "=========================================="
echo "[SUCCESS] All Services Stopped"
echo "=========================================="
echo ""

endlocal
