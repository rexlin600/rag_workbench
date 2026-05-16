@echo off
chcp 65001 >nul 2>&1
setlocal

echo ==========================================
echo RAG Workbench dependency install
echo ==========================================
echo.

set "SCRIPT_DIR=%~dp0"
pushd "%SCRIPT_DIR%..\.."
set "PROJECT_ROOT=%CD%"
popd

cd /d "%PROJECT_ROOT%"

echo Checking required tools...
where uv >nul 2>nul
if errorlevel 1 (
    echo uv is not installed. Installing uv...
    powershell -c "irm https://astral.sh/uv/install.ps1 | iex"
    if errorlevel 1 (
        echo Failed to install uv.
        pause
        exit /b 1
    )
    echo uv was installed. Reopen the terminal and run this script again.
    pause
    exit /b 0
)
echo uv is available.

where npm >nul 2>nul
if errorlevel 1 (
    echo npm is not installed. Install Node.js first.
    pause
    exit /b 1
)
echo npm is available.
echo.

echo ==========================================
echo Step 1: Install API dependencies
echo ==========================================
set "API_DIR=%PROJECT_ROOT%\api"
pushd "%API_DIR%"
if errorlevel 1 (
    echo Failed to enter API directory: %API_DIR%
    pause
    exit /b 1
)

if not exist "pyproject.toml" (
    echo Missing pyproject.toml in %API_DIR%
    pause
    exit /b 1
)

if exist ".venv\Scripts\python.exe" (
    python --version >nul 2>&1
    if errorlevel 1 (
        echo Existing virtual environment looks broken. Recreating it...
        rmdir /s /q .venv 2>nul
    )
)

echo Running: uv sync --extra dev
REM Non-official mirror kept for reference:
REM set UV_DEFAULT_INDEX=https://pypi.tuna.tsinghua.edu.cn/simple/
set UV_DEFAULT_INDEX=https://pypi.org/simple
call uv sync --extra dev
if errorlevel 1 (
    echo API dependency installation failed.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo API virtual environment was not created.
    pause
    exit /b 1
)
popd
echo API dependencies installed.
echo.

echo ==========================================
echo Step 2: Optional PyTorch CUDA upgrade
echo ==========================================
echo Current default is the CPU build.
choice /C YN /M "Upgrade PyTorch to CUDA 12.4 build?"
if errorlevel 2 goto INSTALL_WEB

echo Installing PyTorch CUDA 12.4...
uv pip install pip --python "%API_DIR%\.venv\Scripts\python.exe" >nul 2>&1
"%API_DIR%\.venv\Scripts\python.exe" -m pip install torch==2.6.0+cu124 torchvision==0.21.0+cu124 torchaudio==2.6.0+cu124 --force-reinstall -i https://download.pytorch.org/whl/cu124
if errorlevel 1 (
    echo CUDA install failed. Keeping the CPU build.
    goto VERIFY_TORCH
)

:VERIFY_TORCH
echo Verifying PyTorch...
"%API_DIR%\.venv\Scripts\python.exe" -c "import torch; print('PyTorch:', torch.__version__); print('CUDA Available:', torch.cuda.is_available())"
if errorlevel 1 (
    echo PyTorch verification failed.
    pause
    exit /b 1
)

echo Pinning numpy to a compatible 1.x release...
uv pip install "numpy>=1.24.0,<2.0" --force-reinstall --python "%API_DIR%\.venv\Scripts\python.exe" >nul 2>&1
echo PyTorch verification passed.
echo.

:INSTALL_WEB
echo ==========================================
echo Step 3: Install Web dependencies
echo ==========================================
set "WEB_DIR=%PROJECT_ROOT%\web"
pushd "%WEB_DIR%"
if errorlevel 1 (
    echo Failed to enter Web directory: %WEB_DIR%
    pause
    exit /b 1
)

if not exist "package.json" (
    echo Missing package.json in %WEB_DIR%
    pause
    exit /b 1
)

if exist "package-lock.json" (
    echo Lockfile detected. Running npm ci for a clean, reproducible install...
    REM Non-official mirror kept for reference:
    REM call npm ci --registry=https://registry.npmmirror.com
    call npm ci --registry=https://registry.npmjs.org
    if errorlevel 1 (
        echo npm ci failed. Falling back to npm install...
        REM Non-official mirror kept for reference:
        REM call npm install --registry=https://registry.npmmirror.com
        call npm install --registry=https://registry.npmjs.org
        if errorlevel 1 (
            echo Web dependency installation failed.
            pause
            exit /b 1
        )
    )
) else (
    echo No package-lock.json found. Running npm install...
    REM Non-official mirror kept for reference:
    REM call npm install --registry=https://registry.npmmirror.com
    call npm install --registry=https://registry.npmjs.org
    if errorlevel 1 (
        echo Web dependency installation failed.
        pause
        exit /b 1
    )
)

echo Verifying top-level npm dependencies...
call npm ls --depth=0
if errorlevel 1 (
    echo npm dependency verification failed.
    pause
    exit /b 1
)

echo Building the Web app to verify all imports resolve...
call npm run build
if errorlevel 1 (
    echo Web build verification failed.
    pause
    exit /b 1
)
popd
echo Web dependencies installed and verified.
echo.

echo ==========================================
echo Installation completed
echo ==========================================
echo.
echo Start services with:
echo   scripts\start\start.bat
echo.

endlocal
