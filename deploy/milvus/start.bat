@echo off
REM Milvus Docker Deployment Startup Script (Windows)

setlocal

set "SCRIPT_DIR=%~dp0"
set "API_DIR=%SCRIPT_DIR%..\..\"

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
echo Data directory:  %API_DIR%..\data\db\milvus
echo.
echo View logs: cd %SCRIPT_DIR% ^&^& docker-compose logs -f
echo Stop service: cd %SCRIPT_DIR% ^&^& docker-compose down
echo.
pause
