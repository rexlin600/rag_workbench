@echo off
chcp 65001 >nul 2>&1
setlocal

echo ==========================================
echo RAG Workbench backend test dependency install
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
echo.

echo ==========================================
echo Step 1: Install backend test dependencies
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

echo Running: uv sync --extra dev --extra doc-loaders --extra embedding-local --extra ocr --extra vector-db --extra cloud-api
REM Non-official mirror kept for reference:
REM set UV_DEFAULT_INDEX=https://pypi.tuna.tsinghua.edu.cn/simple/
set UV_DEFAULT_INDEX=https://pypi.org/simple
call uv sync --extra dev --extra doc-loaders --extra embedding-local --extra ocr --extra vector-db --extra cloud-api
if errorlevel 1 (
    echo Backend test dependency installation failed.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo API virtual environment was not created.
    pause
    exit /b 1
)

echo Verifying PyTorch...
"%API_DIR%\.venv\Scripts\python.exe" -c "import torch; print('PyTorch:', torch.__version__); print('CUDA Available:', torch.cuda.is_available())"
if errorlevel 1 (
    echo PyTorch verification failed.
    pause
    exit /b 1
)

echo Pinning numpy to a compatible 1.x release...
uv pip install "numpy>=1.24.0,<2.0" --force-reinstall --python "%API_DIR%\.venv\Scripts\python.exe" >nul 2>&1
popd

echo Backend test dependencies installed.
echo.
echo Run tests with:
echo   cd api ^&^& uv run python -m pytest -q
echo.

endlocal
