@echo off
chcp 65001 >nul 2>&1

setlocal enabledelayedexpansion

echo "=========================================="
echo "RAG Workbench 服务停止脚本"
echo "=========================================="
echo ""

REM 获取脚本所在目录
set "SCRIPT_DIR=%~dp0"
REM 脚本在 scripts/windows/ 下，需要往上两级到达项目根目录
pushd "%SCRIPT_DIR%..\.."
set "PROJECT_ROOT=%CD%"
popd

echo "[信息] 项目根目录: %PROJECT_ROOT%"

REM PID 文件路径
set "API_PID_FILE=%SCRIPT_DIR%.api.pid"
set "WEB_PID_FILE=%SCRIPT_DIR%.web.pid"

REM 停止 API 服务
if exist "%API_PID_FILE%" (
    set /p API_PID=<"%API_PID_FILE%"
    tasklist /FI "PID eq !API_PID!" 2>nul | find "!API_PID!" >nul
    if !errorlevel! equ 0 (
        echo "[停止] 正在停止 API 服务 (PID: !API_PID!)..."
        taskkill /PID !API_PID! /F >nul 2>nul
        timeout /t 1 /nobreak >nul
        del "%API_PID_FILE%" 2>nul
        echo "[成功] API 服务已停止"
    ) else (
        echo "[警告] API 服务未运行"
        del "%API_PID_FILE%" 2>nul
    )
) else (
    echo "[警告] 未找到 API 服务 PID 文件"
    REM 尝试通过端口查找并杀死进程
    for /f "tokens=5" %%a in ('netstat -ano ^| findstr :4000 ^| findstr LISTENING') do (
        set API_PID=%%a
        goto :kill_api
    )
    :kill_api
    if defined API_PID (
        echo "[停止] 发现端口 4000 上的进程 (PID: !API_PID!)，正在停止..."
        taskkill /PID !API_PID! /F >nul 2>nul
        timeout /t 1 /nobreak >nul
        echo "[成功] API 服务已停止"
    )
)

REM 停止 Web 服务
if exist "%WEB_PID_FILE%" (
    set /p WEB_PID=<"%WEB_PID_FILE%"
    tasklist /FI "PID eq !WEB_PID!" 2>nul | find "!WEB_PID!" >nul
    if !errorlevel! equ 0 (
        echo "[停止] 正在停止 Web 服务 (PID: !WEB_PID!)..."
        taskkill /PID !WEB_PID! /F >nul 2>nul
        timeout /t 1 /nobreak >nul
        del "%WEB_PID_FILE%" 2>nul
        echo "[成功] Web 服务已停止"
    ) else (
        echo "[警告] Web 服务未运行"
        del "%WEB_PID_FILE%" 2>nul
    )
) else (
    echo "[警告] 未找到 Web 服务 PID 文件"
    REM 尝试通过端口查找并杀死进程
    for /f "tokens=5" %%a in ('netstat -ano ^| findstr :5173 ^| findstr LISTENING') do (
        set WEB_PID=%%a
        goto :kill_web
    )
    :kill_web
    if defined WEB_PID (
        echo "[停止] 发现端口 5173 上的进程 (PID: !WEB_PID!)，正在停止..."
        taskkill /PID !WEB_PID! /F >nul 2>nul
        timeout /t 1 /nobreak >nul
        echo "[成功] Web 服务已停止"
    )
)

echo ""
echo "=========================================="
echo "[成功] 所有服务已停止"
echo "=========================================="
echo ""
