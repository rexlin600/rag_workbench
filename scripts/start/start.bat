@echo off
chcp 65001 >nul 2>&1
setlocal enabledelayedexpansion

echo ==========================================
echo RAG Workbench 启动服务
echo ==========================================
echo ""

set "SCRIPT_DIR=%~dp0"
pushd "%SCRIPT_DIR%..\.."
set "PROJECT_ROOT=%CD%"
popd

if defined RAGWB_DATA_DIR (
    set "DATA_DIR=%RAGWB_DATA_DIR%"
) else if defined APPDATA (
    set "DATA_DIR=%APPDATA%\RAG Workbench"
) else (
    set "DATA_DIR=%USERPROFILE%\AppData\Roaming\RAG Workbench"
)

if defined RAGWB_CACHE_DIR (
    set "CACHE_DIR=%RAGWB_CACHE_DIR%"
) else if defined LOCALAPPDATA (
    set "CACHE_DIR=%LOCALAPPDATA%\RAG Workbench\Cache"
) else (
    set "CACHE_DIR=%USERPROFILE%\AppData\Local\RAG Workbench\Cache"
)

if defined RAGWB_LOG_DIR (
    set "LOG_ROOT=%RAGWB_LOG_DIR%"
) else if defined LOCALAPPDATA (
    set "LOG_ROOT=%LOCALAPPDATA%\RAG Workbench\Logs"
) else (
    set "LOG_ROOT=%USERPROFILE%\AppData\Local\RAG Workbench\Logs"
)
set "SCRIPT_LOG_DIR=%LOG_ROOT%\scripts"
if not exist "%SCRIPT_LOG_DIR%" mkdir "%SCRIPT_LOG_DIR%" >nul 2>&1

cd /d "%PROJECT_ROOT%"

set "API_PID_FILE=%SCRIPT_DIR%.api.pid"
set "WEB_PID_FILE=%SCRIPT_DIR%.web.pid"

if exist "%API_PID_FILE%" (
    set /p API_PID=<"%API_PID_FILE%"
    tasklist /FI "PID eq !API_PID!" 2>nul | find "!API_PID!" >nul
    if !errorlevel! equ 0 (
        echo API 服务已在运行 (PID: !API_PID!)
        echo 如需重启，请先运行 stop.bat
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
        echo Web 服务已在运行 (PID: !WEB_PID!)
        echo 如需重启，请先运行 stop.bat
        pause
        exit /b 1
    ) else (
        del "%WEB_PID_FILE%" 2>nul
    )
)

echo 启动 API 服务...
if not exist "%PROJECT_ROOT%\api\.env" (
    if exist "%PROJECT_ROOT%\api\.env.example" (
        copy "%PROJECT_ROOT%\api\.env.example" "%PROJECT_ROOT%\api\.env" >nul
        echo 已创建 api\.env，请编辑后重新运行
        pause
        exit /b 1
    ) else (
        echo 未找到 api\.env.example
        pause
        exit /b 1
    )
)

set "API_DEBUG=false"
for /f "tokens=1,* delims==" %%a in ('findstr /B /I "DEBUG=" "%PROJECT_ROOT%\api\.env"') do (
    set "API_DEBUG=%%b"
)
set "API_RELOAD_ARGS="
if /I "!API_DEBUG!"=="true" (
    set "API_RELOAD_ARGS=--reload --timeout-graceful-shutdown 3"
)

echo 运行时目录:
echo   data:  %DATA_DIR%
echo   cache: %CACHE_DIR%
echo   log:   %LOG_ROOT%

cd /d "%PROJECT_ROOT%\api"

uv run python -c "import torch" 2>nul
if errorlevel 1 (
    echo.
    echo ==========================================
    echo 警告: PyTorch 未安装
    echo ==========================================
    echo.
    echo API 服务需要 PyTorch 才能正常运行。
    echo 请先运行安装脚本: scripts\setup\install.bat
    echo.
    pause
    exit /b 1
)

start "RAG-API" /MIN cmd /D /C "cd /d "%PROJECT_ROOT%\api" && uv run uvicorn src.main:app --host 0.0.0.0 --port 8080 !API_RELOAD_ARGS! > "%SCRIPT_LOG_DIR%\api.log" 2>&1"

echo 等待 API 服务就绪...
set /a API_WAIT_COUNT=0
:wait_api
set /a API_WAIT_COUNT+=1
if !API_WAIT_COUNT! gtr 60 (
    echo API 服务启动超时
    pause
    exit /b 1
)
timeout /t 1 /nobreak >nul 2>&1
netstat -ano | findstr :8080 | findstr LISTENING >nul 2>&1
if !errorlevel! equ 0 goto :api_ready
goto :wait_api

:api_ready
for /f "tokens=5" %%a in ('netstat -ano ^| findstr :8080 ^| findstr LISTENING') do (
    set API_PID=%%a
    goto :found_api
)
:found_api
if defined API_PID (
    echo !API_PID! > "%API_PID_FILE%"
    echo API 服务已启动 (PID: !API_PID!)
    echo   文档地址: http://localhost:8080/docs
) else (
    echo API 服务启动失败
    pause
    exit /b 1
)

echo ""
echo 启动 Web 服务...
cd /d "%PROJECT_ROOT%\web"
start "RAG-WEB" /MIN cmd /D /C "npm run dev > "%SCRIPT_LOG_DIR%\web.log" 2>&1"

echo 等待 Web 服务就绪...
set /a WEB_WAIT_COUNT=0
:wait_web
set /a WEB_WAIT_COUNT+=1
if !WEB_WAIT_COUNT! gtr 30 (
    echo Web 服务启动超时
    pause
    exit /b 1
)
timeout /t 1 /nobreak >nul 2>&1
netstat -ano | findstr :9999 | findstr LISTENING >nul 2>&1
if !errorlevel! equ 0 goto :web_ready
goto :wait_web

:web_ready
for /f "tokens=5" %%a in ('netstat -ano ^| findstr :9999 ^| findstr LISTENING') do (
    set WEB_PID=%%a
    goto :found_web
)
:found_web
if defined WEB_PID (
    echo !WEB_PID! > "%WEB_PID_FILE%"
    echo Web 服务已启动 (PID: !WEB_PID!)
    echo   访问地址: http://localhost:9999
) else (
    echo Web 服务启动失败
    pause
    exit /b 1
)

echo ""
echo ==========================================
echo 所有服务已启动！
echo ==========================================
echo ""
echo API 服务: http://localhost:8080/docs
echo Web 界面: http://localhost:9999
echo 日志目录: %SCRIPT_LOG_DIR%
echo ""
echo 停止服务请运行: scripts\stop\stop.bat
echo ""

endlocal
