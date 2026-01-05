@echo off
REM Milvus Docker 停止脚本 (Windows)

setlocal

set "SCRIPT_DIR=%~dp0"

echo ========================================
echo RAG Workbench - Milvus 停止脚本
echo ========================================
echo.

cd /d "%SCRIPT_DIR%"

echo [1/2] 停止 Milvus 服务...
docker-compose -f docker-compose.yml down

echo [✓] Milvus 服务已停止

echo.
echo 如需删除数据，请运行:
echo cd %SCRIPT_DIR% ^&^& docker-compose down -v
echo 然后手动删除: ..\..\db\milvus\
echo.
pause
