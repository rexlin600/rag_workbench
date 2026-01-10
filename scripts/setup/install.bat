@echo off
chcp 65001 >nul 2>&1
setlocal enabledelayedexpansion

echo ==========================================
echo RAG Workbench 依赖安装
echo ==========================================
echo ""

set "SCRIPT_DIR=%~dp0"
pushd "%SCRIPT_DIR%..\.."
set "PROJECT_ROOT=%CD%"
popd

cd /d "%PROJECT_ROOT%"

echo 检查工具安装...
where uv >nul 2>nul
if %errorlevel% neq 0 (
    echo 正在安装 uv...
    powershell -c "irm https://astral.sh/uv/install.ps1 | iex"
    if %errorlevel% neq 0 (
        echo 安装 uv 失败
        pause
        exit /b 1
    )
    echo uv 安装完成，请关闭终端后重新运行
    pause
    exit /b 0
)
echo uv 已安装

where npm >nul 2>nul
if %errorlevel% neq 0 (
    echo 未找到 npm，请先安装 Node.js
    pause
    exit /b 1
)
echo npm 已安装
echo ""

echo 安装 API 基础依赖...
cd /d "%PROJECT_ROOT%\api"
if exist "pyproject.toml" (
    uv sync
    if %errorlevel% neq 0 (
        echo 安装失败
        pause
        exit /b 1
    )
) else (
    echo 未找到 pyproject.toml
    pause
    exit /b 1
)
echo 基础依赖安装完成
echo ""

echo 安装 PyTorch 2.6.0 + CUDA 12.4...
echo 这可能需要几分钟，PyTorch 是一个大型包
uv pip install torch==2.6.0+cu124 torchvision==0.21.0+cu124 torchaudio==2.6.0+cu124 --index-url https://download.pytorch.org/whl/cu124
if %errorlevel% neq 0 (
    echo PyTorch 安装失败
    echo 请确保已安装兼容的 NVIDIA 驱动
    pause
    exit /b 1
)
echo PyTorch 安装完成
echo ""

echo 安装 Web 依赖...
cd /d "%PROJECT_ROOT%\web"
if exist "package.json" (
    call npm install
    if %errorlevel% neq 0 (
        echo 安装失败
        pause
        exit /b 1
    )
) else (
    echo 未找到 package.json
    pause
    exit /b 1
)
echo Web 依赖安装完成
echo ""

echo ==========================================
echo 所有依赖安装完成！
echo ==========================================
echo ""
echo 验证安装:
echo   python -c "import torch; print(torch.__version__); print(torch.cuda.is_available())"
echo ""
echo 启动服务:
echo   运行 scripts\start\start.bat
echo ""

endlocal
