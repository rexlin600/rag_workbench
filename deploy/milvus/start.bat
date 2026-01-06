@echo off
REM Milvus Docker 部署启动脚本 (Windows)

setlocal

set "SCRIPT_DIR=%~dp0"
set "API_DIR=%SCRIPT_DIR%..\..\"

echo ========================================
echo RAG Workbench - Milvus 启动脚本
echo ========================================
echo.

cd /d "%SCRIPT_DIR%"

echo [1/3] 检查 Docker 是否运行...
docker info >nul 2>&1
if errorlevel 1 (
    echo [错误] Docker 未运行，请先启动 Docker Desktop
    pause
    exit /b 1
)
echo [✓] Docker 正在运行

echo.
echo [2/3] 启动 Milvus 服务...
docker-compose -f docker-compose.yml up -d

if errorlevel 1 (
    echo [错误] 启动失败
    pause
    exit /b 1
)

echo [✓] Milvus 服务已启动

echo.
echo [3/3] 等待服务就绪...
timeout /t 5 /nobreak >nul

echo.
echo ========================================
echo 服务启动成功！
echo ========================================
echo.
echo Milvus gRPC:     localhost:19530
echo Attu 管理界面:   http://localhost:3001
echo.
echo 数据目录:        %API_DIR%..\data\db\milvus
echo.
echo 查看日志: cd %SCRIPT_DIR% ^&^& docker-compose logs -f
echo 停止服务: cd %SCRIPT_DIR% ^&^& docker-compose down
echo.
pause
