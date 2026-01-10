@echo off
chcp 65001 >nul 2>&1

setlocal enabledelayedexpansion

echo "=========================================="
echo "RAG Workbench Dependency Installation"
echo "=========================================="
echo ""

set "SCRIPT_DIR=%~dp0"
pushd "%SCRIPT_DIR%..\.."
set "PROJECT_ROOT=%CD%"
popd

echo "[INFO] Changing to project root: %PROJECT_ROOT%"
cd /d "%PROJECT_ROOT%"

echo ""
echo "=========================================="
echo "[CHECK] Checking uv installation..."
echo "=========================================="
where uv >nul 2>nul
if %errorlevel% neq 0 (
    echo "[INSTALL] uv not found, installing..."
    powershell -c "irm https://astral.sh/uv/install.ps1 | iex"
    if %errorlevel% neq 0 (
        echo "[ERROR] Failed to install uv"
        pause
        exit /b 1
    )
    echo "[SUCCESS] uv installed"
    echo "[TIP] Please close this terminal and run again"
    pause
    exit /b 0
) else (
    echo "[SUCCESS] uv already installed"
)

echo ""
echo "=========================================="
echo "[CHECK] Checking npm installation..."
echo "=========================================="
where npm >nul 2>nul
if %errorlevel% neq 0 (
    echo "[ERROR] npm not found, please install Node.js first"
    pause
    exit /b 1
) else (
    echo "[SUCCESS] npm already installed"
)

echo ""
echo "=========================================="
echo "[INSTALL] Installing API Dependencies (Base)"
echo "=========================================="
echo "[INFO] Changing to API directory: %PROJECT_ROOT%\api"
cd /d "%PROJECT_ROOT%\api"
if exist "pyproject.toml" (
    echo "[INSTALL] Installing base API dependencies with uv..."
    uv sync
    if %errorlevel% neq 0 (
        echo "[ERROR] Failed to install API dependencies"
        pause
        exit /b 1
    )
    echo "[SUCCESS] Base API dependencies installed"
) else (
    echo "[ERROR] pyproject.toml not found"
    pause
    exit /b 1
)

echo ""
echo "=========================================="
echo "[INSTALL] Installing Embedding Dependencies (PyTorch 2.6.0)"
echo "=========================================="
echo "[INFO] PyTorch 2.6.0 + CUDA 12.4 for Windows"
echo "[INFO] Compatible with CUDA 13.0 drivers (downward compatible)"
echo "[INFO] Optimized for RTX 40 series GPUs"
echo ""
cd /d "%PROJECT_ROOT%\api"
if exist "pyproject.toml" (
    echo "[INSTALL] Installing PyTorch 2.6.0 with CUDA 12.4 support..."
    echo "[INFO] Using PyTorch official index: https://download.pytorch.org/whl/cu124"
    echo "[INSTALL] This may take a few minutes, PyTorch is a large package..."
    uv pip install torch==2.6.0+cu124 torchvision==0.21.0+cu124 torchaudio==2.6.0+cu124 --index-url https://download.pytorch.org/whl/cu124
    if %errorlevel% neq 0 (
        echo "[ERROR] Failed to install PyTorch"
        echo "[TIP] Make sure you have a compatible NVIDIA driver installed"
        pause
        exit /b 1
    )
    echo "[SUCCESS] PyTorch 2.6.0 + CUDA 12.4 installed"
) else (
    echo "[ERROR] pyproject.toml not found"
    pause
    exit /b 1
)

echo ""
echo "=========================================="
echo "[INSTALL] Installing Web Dependencies"
echo "=========================================="
echo "[INFO] Changing to Web directory: %PROJECT_ROOT%\web"
cd /d "%PROJECT_ROOT%\web"
if exist "package.json" (
    echo "[INSTALL] Installing Web dependencies with npm..."
    call npm install
    if %errorlevel% neq 0 (
        echo "[ERROR] Failed to install Web dependencies"
        pause
        exit /b 1
    )
    echo "[SUCCESS] Web dependencies installed"
) else (
    echo "[ERROR] package.json not found"
    pause
    exit /b 1
)

echo ""
echo "=========================================="
echo "[SUCCESS] All Dependencies Installed"
echo "=========================================="
echo ""
echo "PyTorch Installation Info:"
echo "  - Version: 2.6.0 + CUDA 12.4"
echo "  - GPU: Optimized for RTX 40 series"
echo "  - Features: FP8 support, torch.compile, improved performance"
echo ""
echo "Verification (optional):"
echo "  python -c \"import torch; print(f'PyTorch: {torch.__version__}, CUDA: {torch.cuda.is_available()}')\""
echo ""
echo "Next Steps:"
echo "  Run scripts\start\start.bat to start services"
echo ""

endlocal
