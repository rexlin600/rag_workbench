@echo off
chcp 65001 >nul 2>&1

setlocal enabledelayedexpansion

echo "=========================================="
echo "RAG Workbench 服务启动脚本"
echo "=========================================="
echo ""

REM 获取脚本所在目录
set "SCRIPT_DIR=%~dp0"
REM 脚本在 scripts/windows/ 下，需要往上两级到达项目根目录
pushd "%SCRIPT_DIR%..\.."
set "PROJECT_ROOT=%CD%"
popd

echo "[信息] 项目根目录: %PROJECT_ROOT%"
cd /d "%PROJECT_ROOT%"

REM PID 文件路径
set "API_PID_FILE=%SCRIPT_DIR%.api.pid"
set "WEB_PID_FILE=%SCRIPT_DIR%.web.pid"

REM 检查服务是否已经在运行
if exist "%API_PID_FILE%" (
    set /p API_PID=<"%API_PID_FILE%"
    tasklist /FI "PID eq !API_PID!" 2>nul | find "!API_PID!" >nul
    if !errorlevel! equ 0 (
        echo "[警告] API 服务已在运行 (PID: !API_PID!)"
        echo "       如需重启，请先运行 stop.bat"
        pause
        exit /b 1
    ) else (
        del "%API_PID_FILE%" 2>nul
    )
)

if exist "%WEB_PID_FILE%" (
    set /p WEB_PID=<"%WEB_PID_FILE%"
    tasklist /FI "PID eq !WEB_PID!" 2>nul | find "!WEB_PID!" >nul
    if !errorlevel! equ 0 (
        echo "[警告] Web 服务已在运行 (PID: !WEB_PID!)"
        echo "       如需重启，请先运行 stop.bat"
        pause
        exit /b 1
    ) else (
        del "%WEB_PID_FILE%" 2>nul
    )
)

REM 启动 API 服务
echo ""
echo "=========================================="
echo "[启动] 启动 API 服务"
echo "=========================================="

REM 检查 .env 文件
if not exist "%PROJECT_ROOT%\api\.env" (
    echo "[警告] 未找到 api/.env 文件，正在从 .env.example 复制..."
    if exist "%PROJECT_ROOT%\api\.env.example" (
        copy "%PROJECT_ROOT%\api\.env.example" "%PROJECT_ROOT%\api\.env" >nul
        echo "[成功] 已创建 api/.env 文件，请编辑后重新运行"
        pause
        exit /b 1
    ) else (
        echo "[错误] 未找到 api/.env.example 文件"
        pause
        exit /b 1
    )
)

echo "[信息] 切换到 API 目录"
cd /d "%PROJECT_ROOT%\api"

echo "[信息] 正在启动 API 服务 (端口 4000)..."
start "RAG-API" /MIN cmd /C "uv run uvicorn src.main:app --host 0.0.0.0 --port 4000 --reload"

echo "[等待] 等待 API 服务就绪 (检查端口 4000)..."
set /a API_WAIT_COUNT=0
:wait_api
set /a API_WAIT_COUNT+=1
if !API_WAIT_COUNT! gtr 60 (
    echo "[错误] API 服务启动超时"
    pause
    exit /b 1
)
timeout /t 1 /nobreak >nul 2>&1
netstat -ano | findstr :4000 | findstr LISTENING >nul 2>&1
if !errorlevel! equ 0 goto :api_ready
goto :wait_api

:api_ready
REM 获取进程 PID
for /f "tokens=5" %%a in ('netstat -ano ^| findstr :4000 ^| findstr LISTENING') do (
    set API_PID=%%a
    goto :found_api
)
:found_api
if defined API_PID (
    echo !API_PID! > "%API_PID_FILE%"
    echo "[成功] API 服务已启动"
    echo "       PID: !API_PID!"
    echo "       地址: http://localhost:4000/docs"
) else (
    echo "[错误] API 服务启动失败"
    pause
    exit /b 1
)

REM 启动 Web 服务
echo ""
echo "=========================================="
echo "[启动] 启动 Web 服务"
echo "=========================================="
echo "[信息] 切换到 Web 目录"
cd /d "%PROJECT_ROOT%\web"

echo "[信息] 正在启动 Web 服务 (端口 5173)..."
start "RAG-WEB" /MIN cmd /C "npm run dev"

echo "[等待] 等待 Web 服务就绪 (检查端口 5173)..."
set /a WEB_WAIT_COUNT=0
:wait_web
set /a WEB_WAIT_COUNT+=1
if !WEB_WAIT_COUNT! gtr 30 (
    echo "[错误] Web 服务启动超时"
    pause
    exit /b 1
)
timeout /t 1 /nobreak >nul 2>&1
netstat -ano | findstr :5173 | findstr LISTENING >nul 2>&1
if !errorlevel! equ 0 goto :web_ready
goto :wait_web

:web_ready
REM 获取进程 PID
for /f "tokens=5" %%a in ('netstat -ano ^| findstr :5173 ^| findstr LISTENING') do (
    set WEB_PID=%%a
    goto :found_web
)
:found_web
if defined WEB_PID (
    echo !WEB_PID! > "%WEB_PID_FILE%"
    echo "[成功] Web 服务已启动"
    echo "       PID: !WEB_PID!"
    echo "       地址: http://localhost:5173"
) else (
    echo "[错误] Web 服务启动失败"
    pause
    exit /b 1
)

echo ""
echo "=========================================="
echo "[成功] 所有服务已启动"
echo "=========================================="
echo ""
echo "服务信息："
echo "  API 服务: http://localhost:4000/docs"
echo "  Web 界面: http://localhost:5173"
echo ""
echo "停止服务：运行 stop.bat"
echo ""
