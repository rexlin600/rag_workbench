@echo off
chcp 65001 >nul 2>&1
setlocal

echo ==========================================
echo RAG Workbench service start
echo ==========================================
echo.

set "SCRIPT_DIR=%~dp0"
pushd "%SCRIPT_DIR%..\.."
set "PROJECT_ROOT=%CD%"
popd

set "API_DIR=%PROJECT_ROOT%\api"
set "WEB_DIR=%PROJECT_ROOT%\web"
set "RUN_DIR=%PROJECT_ROOT%\scripts\run"
if defined RAGWB_LOG_DIR (
    set "LOG_DIR=%RAGWB_LOG_DIR%"
) else (
    set "LOG_DIR=%PROJECT_ROOT%\logs"
)

if not exist "%RUN_DIR%" mkdir "%RUN_DIR%"
if not exist "%LOG_DIR%" mkdir "%LOG_DIR%"

where uv >nul 2>nul
if errorlevel 1 (
    echo uv is not installed. Run scripts\setup\install.bat first.
    exit /b 1
)

where npm >nul 2>nul
if errorlevel 1 (
    echo npm is not installed. Install Node.js and run scripts\setup\install.bat first.
    exit /b 1
)

if not exist "%API_DIR%\.venv\Scripts\python.exe" (
    echo Missing API virtual environment: %API_DIR%\.venv
    echo Run scripts\setup\install.bat first.
    exit /b 1
)

if not exist "%WEB_DIR%\node_modules" (
    echo Missing Web dependencies: %WEB_DIR%\node_modules
    echo Run scripts\setup\install.bat first.
    exit /b 1
)

if exist "%RUN_DIR%\api.pid" (
    echo API pid file already exists: %RUN_DIR%\api.pid
    echo Run scripts\stop\stop.bat first if the service is stale.
    exit /b 1
)

if exist "%RUN_DIR%\web.pid" (
    echo Web pid file already exists: %RUN_DIR%\web.pid
    echo Run scripts\stop\stop.bat first if the service is stale.
    exit /b 1
)

echo Starting API on http://localhost:8080 ...
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$p = Start-Process -FilePath 'cmd.exe' -ArgumentList '/c', 'cd /d ""%API_DIR%"" && uv run uvicorn src.main:app --host 0.0.0.0 --port 8080 --reload' -WorkingDirectory '%API_DIR%' -RedirectStandardOutput '%LOG_DIR%\api.out.log' -RedirectStandardError '%LOG_DIR%\api.err.log' -WindowStyle Hidden -PassThru; $p.Id | Set-Content -Encoding ascii '%RUN_DIR%\api.pid'"
if errorlevel 1 (
    echo Failed to start API.
    exit /b 1
)

echo Starting Web on http://localhost:9999 ...
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$p = Start-Process -FilePath 'cmd.exe' -ArgumentList '/c', 'cd /d ""%WEB_DIR%"" && npm run dev -- --host 0.0.0.0 --port 9999' -WorkingDirectory '%WEB_DIR%' -RedirectStandardOutput '%LOG_DIR%\web.out.log' -RedirectStandardError '%LOG_DIR%\web.err.log' -WindowStyle Hidden -PassThru; $p.Id | Set-Content -Encoding ascii '%RUN_DIR%\web.pid'"
if errorlevel 1 (
    echo Failed to start Web.
    call "%PROJECT_ROOT%\scripts\stop\stop.bat"
    exit /b 1
)

echo.
echo Services started.
echo   Web:  http://localhost:9999
echo   API:  http://localhost:8080
echo   Docs: http://localhost:8080/docs
echo.
echo Logs:
echo   %LOG_DIR%\api.out.log
echo   %LOG_DIR%\api.err.log
echo   %LOG_DIR%\web.out.log
echo   %LOG_DIR%\web.err.log
echo.
echo Stop services with:
echo   scripts\stop\stop.bat
echo.

endlocal
