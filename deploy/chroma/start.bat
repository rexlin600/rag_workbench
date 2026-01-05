@echo off
chcp 65001 >nul 2>&1

echo "=========================================="
echo "  启动 ChromaDB 服务"
echo "=========================================="
echo ""

REM 获取脚本所在目录
set "SCRIPT_DIR=%~dp0"
REM 脚本在 deploy/docker/chroma/ 下，需要往上三级到达项目根目录
pushd "%SCRIPT_DIR%..\..\.."
set "PROJECT_ROOT=%CD%"
popd

echo "[信息] 项目根目录: %PROJECT_ROOT%"
echo ""

REM 确保数据目录存在
if not exist "%PROJECT_ROOT%\db\chroma" (
    echo "[创建] 数据目录: %PROJECT_ROOT%\db\chroma"
    mkdir "%PROJECT_ROOT%\db\chroma"
)

REM 启动 Docker Compose
echo "[启动] 启动 ChromaDB 容器..."
cd /d "%SCRIPT_DIR%"
docker-compose up -d

if %errorlevel% neq 0 (
    echo "[错误] ChromaDB 启动失败"
    pause
    exit /b 1
)

echo ""
echo "=========================================="
echo "[成功] ChromaDB 已启动"
echo "=========================================="
echo ""
echo "服务信息："
echo "  ChromaDB API: http://localhost:8000"
echo "  API 文档: http://localhost:8000/docs"
echo "  健康检查: http://localhost:8000/api/v1/heartbeat"
echo ""
echo "查看日志: docker logs -f rag_workbench_chroma"
echo "停止服务: 运行 stop.bat"
echo ""
