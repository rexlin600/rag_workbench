@echo off
REM Chroma 停止脚本 (Windows)

echo 正在停止 Chroma 向量数据库...

REM 停止服务
docker-compose down

if errorlevel 0 (
    echo ✅ Chroma 向量数据库已停止
) else (
    echo ❌ 停止失败，请检查错误信息
    exit /b 1
)

pause
