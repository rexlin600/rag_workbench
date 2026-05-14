@echo off
REM Milvus Docker Stop Script (Windows)

setlocal

set "SCRIPT_DIR=%~dp0"

echo ========================================
echo RAG Workbench - Milvus Stop Script
echo ========================================
echo.

cd /d "%SCRIPT_DIR%"

echo [1/2] Stopping Milvus service...
docker-compose -f docker-compose.yml down

echo [OK] Milvus service stopped

echo.
echo To delete data, run:
echo cd %SCRIPT_DIR% ^&^& docker-compose down -v
echo Then manually delete the host directory pointed to by MILVUS_DATA_DIR
echo.
pause
