@echo off
chcp 65001 >nul 2>&1
setlocal enabledelayedexpansion

echo ==========================================
echo RAG Workbench 停止服务
echo ==========================================
echo ""

set "SCRIPT_DIR=%~dp0"
pushd "%SCRIPT_DIR%..\.."
set "PROJECT_ROOT=%CD%"
popd

set "API_PID_FILE=%SCRIPT_DIR%.api.pid"
set "WEB_PID_FILE=%SCRIPT_DIR%.web.pid"

REM 停止 API 服务
if exist "%API_PID_FILE%" (
    set /p API_PID=<"%API_PID_FILE%"
    tasklist /FI "PID eq !API_PID!" 2>nul | find "!API_PID!" >nul
    if !errorlevel! equ 0 (
        echo 停止 API 服务 (PID: !API_PID!)...
        taskkill /PID !API_PID! /F >nul 2>nul
        timeout /t 1 /nobreak >nul
        del "%API_PID_FILE%" 2>nul
        echo API 服务已停止
    ) else (
        echo API 服务未运行
        del "%API_PID_FILE%" 2>nul
    )
) else (
    echo 未找到 API 服务 PID 文件
    for /f "tokens=5" %%a in ('netstat -ano ^| findstr :8080 ^| findstr LISTENING') do (
        set API_PID=%%a
        goto :kill_api
    )
    :kill_api
    if defined API_PID (
        echo 发现 API 服务进程 (PID: !API_PID!)，正在停止...
        taskkill /PID !API_PID! /F >nul 2>nul
        timeout /t 1 /nobreak >nul
        echo API 服务已停止
    )
)

REM 停止 Web 服务
if exist "%WEB_PID_FILE%" (
    set /p WEB_PID=<"%WEB_PID_FILE%"
    tasklist /FI "PID eq !WEB_PID!" 2>nul | find "!WEB_PID!" >nul
    if !errorlevel! equ 0 (
        echo 停止 Web 服务 (PID: !WEB_PID!)...
        taskkill /PID !WEB_PID! /F >nul 2>nul
        timeout /t 1 /nobreak >nul
        del "%WEB_PID_FILE%" 2>nul
        echo Web 服务已停止
    ) else (
        echo Web 服务未运行
        del "%WEB_PID_FILE%" 2>nul
    )
) else (
    echo 未找到 Web 服务 PID 文件
    for /f "tokens=5" %%a in ('netstat -ano ^| findstr :9999 ^| findstr LISTENING') do (
        set WEB_PID=%%a
        goto :kill_web
    )
    :kill_web
    if defined WEB_PID (
        echo 发现 Web 服务进程 (PID: !WEB_PID!)，正在停止...
        taskkill /PID !WEB_PID! /F >nul 2>nul
        timeout /t 1 /nobreak >nul
        echo Web 服务已停止
    )
)

echo ""
echo ==========================================
echo 所有服务已停止
echo ==========================================
echo ""

endlocal
