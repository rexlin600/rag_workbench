@echo off
chcp 65001 >nul 2>&1

echo "=========================================="
echo "  Stopping ChromaDB Service"
echo "=========================================="
echo ""

REM Get script directory
set "SCRIPT_DIR=%~dp0"

REM Stop Docker Compose
echo "[STOP] Stopping ChromaDB container..."
cd /d "%SCRIPT_DIR%"
docker-compose down

if %errorlevel% neq 0 (
    echo "[ERROR] ChromaDB failed to stop"
    pause
    exit /b 1
)

echo ""
echo "=========================================="
echo "[SUCCESS] ChromaDB stopped"
echo "=========================================="
echo ""
