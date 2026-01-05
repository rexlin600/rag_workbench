@echo off
chcp 65001 >nul 2>&1

echo "=========================================="
echo "  停止 ChromaDB 服务"
echo "=========================================="
echo ""

REM 获取脚本所在目录
set "SCRIPT_DIR=%~dp0"

REM 停止 Docker Compose
echo "[停止] 停止 ChromaDB 容器..."
cd /d "%SCRIPT_DIR%"
docker-compose down

if %errorlevel% neq 0 (
    echo "[错误] ChromaDB 停止失败"
    pause
    exit /b 1
)

echo ""
echo "=========================================="
echo "[成功] ChromaDB 已停止"
echo "=========================================="
echo ""
