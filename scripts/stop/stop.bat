@echo off
chcp 65001 >nul 2>&1
setlocal

echo ==========================================
echo RAG Workbench Stop Services
echo ==========================================
echo.

set "SCRIPT_DIR=%~dp0"
pushd "%SCRIPT_DIR%..\.."
set "PROJECT_ROOT=%CD%"
popd

set "API_PID_FILE=%SCRIPT_DIR%.api.pid"
set "WEB_PID_FILE=%SCRIPT_DIR%.web.pid"
set "API_PID="
set "WEB_PID="

if exist "%API_PID_FILE%" goto api_from_file
echo API PID file not found
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":8080" ^| findstr "LISTENING"') do set "API_PID=%%a"
if not defined API_PID goto api_done
echo Found API process (PID: %API_PID%), stopping...
taskkill /PID %API_PID% /T /F >nul 2>nul
timeout /t 1 /nobreak >nul
echo API service stopped
goto api_done

:api_from_file
set /p API_PID=<"%API_PID_FILE%"
tasklist /FI "PID eq %API_PID%" 2>nul | find "%API_PID%" >nul
if errorlevel 1 goto api_not_running
echo Stopping API service (PID: %API_PID%)...
taskkill /PID %API_PID% /T /F >nul 2>nul
timeout /t 1 /nobreak >nul
del "%API_PID_FILE%" 2>nul
echo API service stopped
goto api_done

:api_not_running
echo API service is not running
del "%API_PID_FILE%" 2>nul

:api_done
if exist "%WEB_PID_FILE%" goto web_from_file
echo Web PID file not found
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":9999" ^| findstr "LISTENING"') do set "WEB_PID=%%a"
if not defined WEB_PID goto web_done
echo Found Web process (PID: %WEB_PID%), stopping...
taskkill /PID %WEB_PID% /T /F >nul 2>nul
timeout /t 1 /nobreak >nul
echo Web service stopped
goto web_done

:web_from_file
set /p WEB_PID=<"%WEB_PID_FILE%"
tasklist /FI "PID eq %WEB_PID%" 2>nul | find "%WEB_PID%" >nul
if errorlevel 1 goto web_not_running
echo Stopping Web service (PID: %WEB_PID%)...
taskkill /PID %WEB_PID% /T /F >nul 2>nul
timeout /t 1 /nobreak >nul
del "%WEB_PID_FILE%" 2>nul
echo Web service stopped
goto web_done

:web_not_running
echo Web service is not running
del "%WEB_PID_FILE%" 2>nul

:web_done
echo.
echo ==========================================
echo All services stopped
echo ==========================================
echo.

endlocal
