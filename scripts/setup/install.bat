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

echo "[INSTALL] Checking uv installation..."
where uv >nul 2>nul
if %errorlevel% neq 0 (
    echo "[ERROR] uv not found, installing..."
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
echo "[INSTALL] Checking npm installation..."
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
echo "[INSTALL] Installing API Dependencies"
echo "=========================================="
echo "[INFO] Changing to API directory: %PROJECT_ROOT%\api"
cd /d "%PROJECT_ROOT%\api"
if exist "pyproject.toml" (
    echo "[INSTALL] Installing API dependencies with uv..."
    uv sync
    if %errorlevel% neq 0 (
        echo "[ERROR] Failed to install API dependencies"
        pause
        exit /b 1
    )
    echo "[SUCCESS] API dependencies installed"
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
echo "Next Steps:"
echo "  Run scripts\start\start.bat to start services"
echo ""

endlocal
