@echo off
chcp 65001 >nul 2>&1
setlocal

echo ==========================================
echo RAG Workbench dependency uninstall
echo ==========================================
echo.
echo This removes:
echo   - Python virtual environment (api\.venv)
echo   - Web dependencies (web\node_modules)
echo.
echo Lockfiles are preserved for reproducible installs.
echo.

set "SCRIPT_DIR=%~dp0"
pushd "%SCRIPT_DIR%..\.."
set "PROJECT_ROOT=%CD%"
popd

set /p confirm="Continue? Enter Y to proceed: "
if /i not "%confirm%"=="Y" (
    echo Uninstall cancelled.
    pause
    exit /b 0
)

echo.
echo Removing installed dependencies...
echo.

cd /d "%PROJECT_ROOT%\api"
if exist ".venv" (
    echo Removing api\.venv...
    rmdir /s /q .venv 2>nul
    if exist ".venv" (
        echo Standard delete failed, retrying with forced removal...
        taskkill /f /im uvicorn.exe >nul 2>&1
        taskkill /f /im python.exe >nul 2>&1
        timeout /t 1 /nobreak >nul
        rmdir /s /q .venv 2>nul
        rd /s /q ".venv" 2>nul
    )
    if exist ".venv" (
        echo WARNING: Some files in api\.venv could not be deleted.
        echo         Please close any running processes and try again.
    ) else (
        echo Removed api\.venv
    )
) else (
    echo api\.venv not found. Skipping.
)

cd /d "%PROJECT_ROOT%\web"
if exist "node_modules" (
    echo Removing web\node_modules...
    rmdir /s /q node_modules 2>nul
    if exist "node_modules" (
        echo Standard delete failed, retrying with forced removal...
        taskkill /f /im node.exe >nul 2>&1
        timeout /t 1 /nobreak >nul
        rmdir /s /q node_modules 2>nul
        rd /s /q "node_modules" 2>nul
    )
    if exist "node_modules" (
        echo WARNING: Some files in web\node_modules could not be deleted.
        echo         Please close any running processes and try again.
    ) else (
        echo Removed web\node_modules
    )
) else (
    echo web\node_modules not found. Skipping.
)

echo.
echo ==========================================
echo Uninstall completed
echo ==========================================
echo.
echo Reinstall with scripts\setup\install.bat
echo.

endlocal
pause
