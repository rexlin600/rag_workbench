@echo off
chcp 65001 >nul 2>&1
setlocal

echo ==========================================
echo RAG Workbench service stop
echo ==========================================
echo.

set "SCRIPT_DIR=%~dp0"
pushd "%SCRIPT_DIR%..\.."
set "PROJECT_ROOT=%CD%"
popd

set "RUN_DIR=%PROJECT_ROOT%\scripts\run"

call :stop_service api
call :stop_service web
call :stop_project_processes
call :stop_port api 8080
call :stop_port web 9999

echo.
echo Stop completed.
echo.
endlocal
exit /b 0

:stop_service
set "SERVICE=%~1"
set "PID_FILE=%RUN_DIR%\%SERVICE%.pid"

if not exist "%PID_FILE%" (
    echo %SERVICE% is not running: missing %PID_FILE%
    exit /b 0
)

set /p PID=<"%PID_FILE%"
if "%PID%"=="" (
    echo %SERVICE% pid file is empty. Removing it.
    del /f /q "%PID_FILE%" >nul 2>nul
    exit /b 0
)

tasklist /FI "PID eq %PID%" 2>nul | findstr /R /C:"[ ]%PID%[ ]" >nul 2>nul
if errorlevel 1 (
    echo %SERVICE% process %PID% is not running. Removing stale pid file.
    del /f /q "%PID_FILE%" >nul 2>nul
    exit /b 0
)

echo Stopping %SERVICE% process tree: %PID%
taskkill /PID %PID% /T /F >nul 2>nul
if errorlevel 1 (
    echo Failed to stop %SERVICE% process %PID%.
    exit /b 1
)

del /f /q "%PID_FILE%" >nul 2>nul
echo %SERVICE% stopped.
exit /b 0

:stop_project_processes
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$root = '%PROJECT_ROOT%'; $names = @('python.exe','uv.exe','node.exe'); Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -and ($names -contains $_.Name) -and $_.CommandLine.Contains($root) -and ($_.CommandLine -match 'uvicorn|vite|npm') } | ForEach-Object { Write-Host ('Stopping project process: ' + $_.ProcessId + ' ' + $_.Name); & taskkill.exe /PID $_.ProcessId /T /F | Out-Null }"
exit /b 0

:stop_port
set "SERVICE=%~1"
set "PORT=%~2"

for /f "tokens=5" %%P in ('netstat -ano ^| findstr /R /C:":%PORT% .*LISTENING"') do (
    if not "%%P"=="0" call :kill_listener "%SERVICE%" "%PORT%" "%%P"
)
exit /b 0

:kill_listener
set "SERVICE=%~1"
set "PORT=%~2"
set "PID=%~3"

tasklist /FI "PID eq %PID%" 2>nul | findstr /R /C:"[ ]%PID%[ ]" >nul 2>nul
if errorlevel 1 (
    echo %SERVICE% listener on port %PORT% has non-task PID %PID%; skipping.
    exit /b 0
)

echo Stopping %SERVICE% listener on port %PORT%: %PID%
taskkill /PID %PID% /T /F >nul 2>nul
exit /b 0
