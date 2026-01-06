@echo off
chcp 65001 >nul 2>&1

setlocal enabledelayedexpansion

echo "=========================================="
echo "RAG Workbench 依赖安装脚本"
echo "=========================================="
echo ""

REM 获取脚本所在目录
set "SCRIPT_DIR=%~dp0"
REM 脚本在 scripts/windows/ 下，需要往上两级到达项目根目录
pushd "%SCRIPT_DIR%..\.."
set "PROJECT_ROOT=%CD%"
popd

echo "[信息] 切换到项目根目录: %PROJECT_ROOT%"
cd /d "%PROJECT_ROOT%"

REM 检查 uv 是否安装
echo "[安装] 检查 uv 是否安装..."
where uv >nul 2>nul
if %errorlevel% neq 0 (
    echo "[错误] uv 未安装，正在安装..."
    powershell -c "irm https://astral.sh/uv/install.ps1 | iex"
    if %errorlevel% neq 0 (
        echo "[错误] uv 安装失败"
        exit /b 1
    )
    echo "[成功] uv 安装完成"
    echo "[提示] 请关闭当前终端，重新打开后运行此脚本"
    exit /b 0
) else (
    echo "[成功] uv 已安装"
)

REM 检查 npm 是否安装
echo ""
echo "[安装] 检查 npm 是否安装..."
where npm >nul 2>nul
if %errorlevel% neq 0 (
    echo "[错误] npm 未安装，请先安装 Node.js"
    exit /b 1
) else (
    echo "[成功] npm 已安装"
)

echo ""
echo "=========================================="
echo "[安装] 安装 API 依赖..."
echo "=========================================="
echo "[信息] 切换到 API 目录: %PROJECT_ROOT%\api"
cd /d "%PROJECT_ROOT%\api"
if exist "pyproject.toml" (
    echo "[安装] 正在使用 uv 安装 API 依赖..."
    uv sync
    if %errorlevel% neq 0 (
        echo "[错误] API 依赖安装失败"
        exit /b 1
    )
    echo "[成功] API 依赖安装完成"
) else (
    echo "[错误] 未找到 pyproject.toml 文件"
    exit /b 1
)

echo ""
echo "=========================================="
echo "[安装] 安装 Web 依赖..."
echo "=========================================="
echo "[信息] 切换到 Web 目录: %PROJECT_ROOT%\web"
cd /d "%PROJECT_ROOT%\web"
if exist "package.json" (
    echo "[安装] 正在使用 npm 安装 Web 依赖..."
    call npm install
    if %errorlevel% neq 0 (
        echo "[错误] Web 依赖安装失败"
        exit /b 1
    )
    echo "[成功] Web 依赖安装完成"
) else (
    echo "[错误] 未找到 package.json 文件"
    exit /b 1
)

echo ""
echo "=========================================="
echo "[成功] 所有依赖安装完成！"
echo "=========================================="
echo ""
echo "下一步："
echo "  运行 scripts\windows\start.bat 启动服务"
echo ""
