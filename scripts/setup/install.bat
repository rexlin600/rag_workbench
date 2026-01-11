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

echo ==========================================
echo Step 1: 安装 API 基础依赖（含 PyTorch CPU 版本）
echo ==========================================
echo 项目根目录: %PROJECT_ROOT%

set "API_DIR=%PROJECT_ROOT%\api"
pushd "%API_DIR%"
if errorlevel 1 (
    echo 无法切换到 API 目录: %API_DIR%
    pause
    exit /b 1
)
echo 当前目录: %CD%
if exist "pyproject.toml" (
    REM 检查虚拟环境是否损坏
    if exist ".venv\Scripts\python.exe" (
        python --version >nul 2>&1
        if errorlevel 1 (
            echo 检测到虚拟环境损坏，正在重建...
            rmdir /s /q .venv 2>nul
        )
    )
    echo 正在安装依赖（包括 PyTorch CPU 版本）...
    echo 这是默认配置，确保在所有平台上都能运行
    echo.
    echo 执行命令: uv sync --no-dev
    echo 工作目录: %CD%
    echo.
    echo 正在安装依赖...
    echo @echo off > "%TEMP%\uv_sync_temp.bat"
    echo cd /d "%CD%" >> "%TEMP%\uv_sync_temp.bat"
    echo uv sync --no-dev >> "%TEMP%\uv_sync_temp.bat"
    call "%TEMP%\uv_sync_temp.bat"
    del "%TEMP%\uv_sync_temp.bat" 2>nul
    if not exist ".venv\Scripts\python.exe" (
        echo.
        echo 基础依赖安装失败：未找到虚拟环境
        echo.
        echo 请尝试手动执行：
        echo   cd %API_DIR%
        echo   uv sync --no-dev
        pause
        exit /b 1
    )
) else (
    echo 未找到 pyproject.toml
    pause
    exit /b 1
)
popd
echo 基础依赖安装完成
echo.

echo ==========================================
echo Step 2: PyTorch GPU 加速（可选）
echo ==========================================
echo.
echo 当前已安装: PyTorch 2.6.0 CPU 版本
echo.
echo 是否需要升级到 CUDA 版本以启用 GPU 加速？
echo.
echo 选项说明:
echo   [Y] 是 - 升级到 CUDA 12.4 版本
echo         - 适用于: NVIDIA RTX 40/30 系列
echo         - 大小: 约 2.4GB
echo         - 需要: NVIDIA 显卡和兼容驱动
echo.
echo   [N] 否 - 保持 CPU 版本
echo         - 适用于: 无 GPU、macOS、纯计算环境
echo         - 大小: 约 200MB
echo         - 性能: 较慢但兼容性最好
echo.

choice /C YN /M "是否升级到 CUDA 版本"

if errorlevel 2 goto INSTALL_WEB

echo.
echo [1/2] 正在升级到 PyTorch CUDA 12.4...
echo 大小: 约 2.4GB
echo 预计时间: 3-10 分钟（取决于网络速度）
echo.
uv pip install torch==2.6.0+cu124 torchvision==0.21.0+cu124 torchaudio==2.6.0+cu124 --force-reinstall --index-url https://download.pytorch.org/whl/cu124 --python "%API_DIR%\.venv\Scripts\python.exe"
if %errorlevel% neq 0 (
    echo.
    echo CUDA 版本安装失败，保持 CPU 版本
    echo 如需手动安装，请访问: https://pytorch.org/get-started/locally/
    goto FIX_NUMPY
)
echo PyTorch CUDA 12.4 升级完成
echo.

:FIX_NUMPY
echo [2/2] 验证 PyTorch 安装...
"%API_DIR%\.venv\Scripts\python.exe" -c "import torch; print('PyTorch:', torch.__version__); print('CUDA Available:', torch.cuda.is_available())"
if %errorlevel% neq 0 (
    echo PyTorch 验证失败
    pause
    exit /b 1
)

echo 修复 numpy 版本以保证兼容性...
uv pip install "numpy>=1.24.0,<2.0" --force-reinstall --python "%API_DIR%\.venv\Scripts\python.exe" >nul 2>&1
echo numpy 已降级到 1.x
echo PyTorch 安装验证通过
echo.

:INSTALL_WEB
echo ==========================================
echo Step 3: 安装 Web 依赖
echo ==========================================
popd
cd /d "%PROJECT_ROOT%\web"
if exist "package.json" (
    call npm install
    if %errorlevel% neq 0 (
        echo Web 依赖安装失败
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
echo 验证 PyTorch:
echo   python -c "import torch; print(torch.__version__); print(torch.cuda.is_available())"
echo ""
echo 启动服务:
echo   运行 scripts\start\start.bat
echo ""
echo 注意: 启动服务时不会重新安装 PyTorch
echo ""

endlocal
