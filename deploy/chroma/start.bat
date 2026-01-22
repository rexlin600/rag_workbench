@echo off
chcp 65001 >nul 2>&1

echo "=========================================="
echo "  Starting ChromaDB Service"
echo "=========================================="
echo ""

REM Get script directory
set "SCRIPT_DIR=%~dp0"
REM Script is in deploy/docker/chroma/, need to go up 3 levels to project root
pushd "%SCRIPT_DIR%..\..\.."
set "PROJECT_ROOT=%CD%"
popd

echo "[INFO] Project root: %PROJECT_ROOT%"
echo ""

REM Ensure data directory exists
if not exist "%PROJECT_ROOT%\db\chroma" (
    echo "[CREATE] Data directory: %PROJECT_ROOT%\db\chroma"
    mkdir "%PROJECT_ROOT%\db\chroma"
)

REM Start Docker Compose
echo "[START] Starting ChromaDB container..."
cd /d "%SCRIPT_DIR%"
docker-compose up -d

if %errorlevel% neq 0 (
    echo "[ERROR] ChromaDB failed to start"
    pause
    exit /b 1
)

echo ""
echo "=========================================="
echo "[SUCCESS] ChromaDB started"
echo "=========================================="
echo ""
echo "Service Info:"
echo "  ChromaDB API: http://localhost:8000"
echo "  API Docs: http://localhost:8000/docs"
echo "  Health Check: http://localhost:8000/api/v1/heartbeat"
echo ""
echo "View logs: docker logs -f rag_workbench_chroma"
echo "Stop service: Run stop.bat"
echo ""
