@echo off
REM Chroma 启动脚本 (Windows)

echo 正在启动 Chroma 向量数据库...

REM 检查 Docker 是否运行
docker info >nul 2>&1
if errorlevel 1 (
    echo 错误: Docker 未运行，请先启动 Docker
    exit /b 1
)

REM 启动服务
docker-compose up -d

if errorlevel 0 (
    echo.
    echo ✅ Chroma 向量数据库启动成功！
    echo.
    echo 访问信息：
    echo   - Chroma HTTP API: http://localhost:8000
    echo.
    echo 查看日志: docker-compose logs -f chroma
    echo 停止服务: stop.bat 或 docker-compose down
) else (
    echo ❌ Chroma 启动失败，请检查错误信息
    exit /b 1
)

pause
