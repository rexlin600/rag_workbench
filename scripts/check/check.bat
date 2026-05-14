@echo off
chcp 65001 >nul 2>&1
setlocal enabledelayedexpansion

cls
echo.
echo ==========================================
echo   RAG Workbench 环境检查
echo ==========================================
echo.

set "SCRIPT_DIR=%~dp0"
pushd "%SCRIPT_DIR%..\.."
set "PROJECT_ROOT=%CD%"
popd

set "API_DIR=%PROJECT_ROOT%\api"
set "VENV_PYTHON=%API_DIR%\.venv\Scripts\python.exe"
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
    set "LOG_DIR=%RAGWB_LOG_DIR%"
) else if defined LOCALAPPDATA (
    set "LOG_DIR=%LOCALAPPDATA%\RAG Workbench\Logs"
) else (
    set "LOG_DIR=%USERPROFILE%\AppData\Local\RAG Workbench\Logs"
)

REM ==========================================
REM 1. Python 虚拟环境
REM ==========================================
echo [1/5] Python 虚拟环境
echo ------------------------------------------------
if exist "%VENV_PYTHON%" (
    for /f "tokens=*" %%i in ('"%VENV_PYTHON%" --version 2^>^&1') do set PYTHON_VERSION=%%i
    echo   状态: √ 正常
    echo   版本: !PYTHON_VERSION!
    echo   路径: %VENV_PYTHON%
) else (
    echo   状态: × 不存在
    echo   提示: 请运行 scripts\setup\install.bat
    goto :END
)
echo.

REM ==========================================
REM 2. PyTorch 环境
REM ==========================================
echo [2/5] PyTorch 环境
echo ------------------------------------------------
"%VENV_PYTHON%" -c "import torch" >nul 2>&1
if errorlevel 1 (
    echo   状态: × 未安装
) else (
    echo   状态: √ 已安装
    echo.
    "%VENV_PYTHON%" -c "import torch; print('  版本:       ', torch.__version__)" 2>nul
    "%VENV_PYTHON%" -c "import torch; print('  CUDA:       ', torch.cuda.is_available())" 2>nul
    "%VENV_PYTHON%" -c "import torch; print('  CUDA 版本:  ', torch.version.cuda if torch.cuda.is_available() else 'N/A')" 2>nul
    "%VENV_PYTHON%" -c "import torch; print('  GPU 数量:   ', torch.cuda.device_count() if torch.cuda.is_available() else 0)" 2>nul
)
echo.

REM ==========================================
REM 3. 核心依赖清单
REM ==========================================
echo [3/5] 已安装包清单
echo ------------------------------------------------
echo   正在获取包列表...
echo.

REM 创建临时 Python 脚本获取所有包
echo import pkg_resources; installed = sorted([(d.project_name, d.version) for d in pkg_resources.working_set], key=lambda x: x[0]); [print(f"  {name:<30} {version}") for name, version in installed]; print(f"  {'='*50}"); print(f"  总计: {len(installed)} 个包") > "%TEMP%\get_packages.py"
"%VENV_PYTHON%" "%TEMP%\get_packages.py" 2>nul
del "%TEMP%\get_packages.py" 2>nul
echo.

REM ==========================================
REM 4. 缺失依赖
REM ==========================================
echo [4/5] 缺失依赖检查
echo ------------------------------------------------
set MISSING=
for %%p in (fastapi uvicorn sqlmodel aiomysql pymilvus torch numpy) do (
    "%VENV_PYTHON%" -c "import %%p" >nul 2>&1
    if errorlevel 1 (
        set MISSING=!MISSING! %%p
    )
)
if defined MISSING (
    echo   状态: × 缺少依赖
    echo   缺失:!MISSING!
) else (
    echo   状态: √ 完整
)
echo.

REM ==========================================
REM 5. 其他环境
REM ==========================================
echo [5/5] 其他环境
echo ------------------------------------------------

REM Node.js
where node >nul 2>&1
if errorlevel 1 (
    echo   Node.js: × 未安装
) else (
    for /f %%v in ('node --version 2^>^&1') do echo   Node.js: √ %%v
)

REM npm
where npm >nul 2>&1
if errorlevel 1 (
    echo   npm:     × 未安装
) else (
    for /f %%v in ('npm --version 2^>^&1') do echo   npm:     √ %%v
)

REM Web 依赖
if exist "%PROJECT_ROOT%\web\node_modules" (
    echo   Web依赖: √ 已安装
) else (
    echo   Web依赖: × 未安装
)

REM 配置文件
if exist "%API_DIR%\.env" (
    echo   .env:    √ 已配置
) else (
    echo   .env:    × 未配置
)
echo   Data目录:  %DATA_DIR%
echo   Cache目录: %CACHE_DIR%
echo   Log目录:   %LOG_DIR%
echo.

:END
echo ==========================================
echo.
echo 快捷操作:
echo   安装依赖   scripts\setup\install.bat
echo   启动服务   scripts\start\start.bat
echo   停止服务   scripts\stop\stop.bat
echo.
endlocal
pause
