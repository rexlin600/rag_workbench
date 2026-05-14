@echo off
REM Milvus Docker Deployment Startup Script (Windows)

setlocal

set "SCRIPT_DIR=%~dp0"
set "API_DIR=%SCRIPT_DIR%..\..\"
if defined MILVUS_DATA_DIR (
    set "MILVUS_HOST_DIR=%MILVUS_DATA_DIR%"
) else if defined RAGWB_DATA_DIR (
    set "MILVUS_HOST_DIR=%RAGWB_DATA_DIR%\db\milvus"
) else if defined APPDATA (
    set "MILVUS_HOST_DIR=%APPDATA%\RAG Workbench\db\milvus"
) else (
    set "MILVUS_HOST_DIR=%USERPROFILE%\AppData\Roaming\RAG Workbench\db\milvus"
)
set "MILVUS_DATA_DIR=%MILVUS_HOST_DIR%"
if not exist "%MILVUS_DATA_DIR%" mkdir "%MILVUS_DATA_DIR%" >nul 2>&1

echo ========================================
echo RAG Workbench - Milvus Startup Script
echo ========================================
echo.

cd /d "%SCRIPT_DIR%"

echo [1/3] Checking if Docker is running...
docker info >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Docker is not running, please start Docker Desktop first
    pause
    exit /b 1
)
echo [OK] Docker is running

echo.
echo [2/3] Starting Milvus service...
docker-compose -f docker-compose.yml up -d

if errorlevel 1 (
    echo [ERROR] Failed to start
    pause
    exit /b 1
)

echo [OK] Milvus service started

echo.
echo [3/3] Waiting for service to be ready...
timeout /t 5 /nobreak >nul

echo.
echo ========================================
echo Service started successfully!
echo ========================================
echo.
echo Milvus gRPC:     localhost:19530
echo Attu Dashboard:  http://localhost:3001
echo.
echo Data directory:  %MILVUS_DATA_DIR%
echo.
echo View logs: cd %SCRIPT_DIR% ^&^& docker-compose logs -f
echo Stop service: cd %SCRIPT_DIR% ^&^& docker-compose down
echo.
pause
