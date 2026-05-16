@echo off
chcp 65001 >nul 2>&1
setlocal

echo ==========================================
echo Upgrade PyTorch to CUDA 12.4
echo ==========================================
echo.

set "SCRIPT_DIR=%~dp0"
pushd "%SCRIPT_DIR%..\.."
set "PROJECT_ROOT=%CD%"
popd

set "API_DIR=%PROJECT_ROOT%\api"
set "PYTHON_EXE=%API_DIR%\.venv\Scripts\python.exe"

if not exist "%PYTHON_EXE%" (
    echo Missing virtual environment: %PYTHON_EXE%
    echo Run scripts\setup\install.bat first.
    pause
    exit /b 1
)

echo Installing CUDA 12.4 build from the official PyTorch index...
uv pip install pip --python "%PYTHON_EXE%" >nul 2>&1
"%PYTHON_EXE%" -m pip install torch==2.6.0+cu124 torchvision==0.21.0+cu124 torchaudio==2.6.0+cu124 --force-reinstall --index-url https://download.pytorch.org/whl/cu124
if errorlevel 1 (
    echo CUDA upgrade failed.
    pause
    exit /b 1
)

echo Pinning numpy to a compatible 1.x release...
uv pip install "numpy>=1.24.0,<2.0" --force-reinstall --python "%PYTHON_EXE%" >nul 2>&1

echo Verifying PyTorch...
"%PYTHON_EXE%" -c "import torch; print('PyTorch:', torch.__version__); print('CUDA Available:', torch.cuda.is_available())"
if errorlevel 1 (
    echo PyTorch verification failed.
    pause
    exit /b 1
)

echo CUDA upgrade completed.
echo.
endlocal
