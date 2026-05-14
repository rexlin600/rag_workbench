@echo off
chcp 65001 >nul 2>&1

echo "=========================================="
echo "  Starting ChromaDB Service"
echo "=========================================="
echo ""

set "SCRIPT_DIR=%~dp0"
if defined CHROMA_DATA_DIR (
    set "CHROMA_HOST_DIR=%CHROMA_DATA_DIR%"
) else if defined RAGWB_DATA_DIR (
    set "CHROMA_HOST_DIR=%RAGWB_DATA_DIR%\db\chroma"
) else if defined APPDATA (
    set "CHROMA_HOST_DIR=%APPDATA%\RAG Workbench\db\chroma"
) else (
    set "CHROMA_HOST_DIR=%USERPROFILE%\AppData\Roaming\RAG Workbench\db\chroma"
)
set "CHROMA_DATA_DIR=%CHROMA_HOST_DIR%"
if not exist "%CHROMA_DATA_DIR%" mkdir "%CHROMA_DATA_DIR%"

echo "[INFO] Chroma data dir: %CHROMA_DATA_DIR%"
echo ""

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
echo "  Data dir: %CHROMA_DATA_DIR%"
echo ""
echo "View logs: docker logs -f rag_workbench_chroma"
echo "Stop service: Run stop.bat"
echo ""
