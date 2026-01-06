@echo off
chcp 65001 >nul 2>&1

setlocal enabledelayedexpansion

echo "=========================================="
echo "RAG Workbench Database Backup"
echo "=========================================="
echo ""

set "SCRIPT_DIR=%~dp0"
pushd "%SCRIPT_DIR%..\.."
set "PROJECT_ROOT=%CD%"
popd

echo "[INFO] Project Root: %PROJECT_ROOT%"
echo ""

set "ENV_FILE=%PROJECT_ROOT%\api\.env"
set "OUTPUT_FILE=%PROJECT_ROOT%\api\sql\rag_workbench.sql"

if not exist "%ENV_FILE%" (
    echo "[ERROR] Config file not found: %ENV_FILE%"
    echo "        Please ensure api\.env file exists"
    pause
    exit /b 1
)

echo "[INFO] Reading database config..."

for /f "usebackq tokens=1,2 delims==" %%a in ("%ENV_FILE%") do (
    set "line=%%a"
    cmd /c "echo !line! | findstr /r /c:^#" >nul"
    if errorlevel 1 (
        if not "%%a"=="" (
            set "%%a=%%b"
        )
    )
)

if not defined DB_HOST (
    echo "[ERROR] DB_HOST not found in .env file"
    pause
    exit /b 1
)
if not defined DB_PORT (
    echo "[ERROR] DB_PORT not found in .env file"
    pause
    exit /b 1
)
if not defined DB_USER (
    echo "[ERROR] DB_USER not found in .env file"
    pause
    exit /b 1
)
if not defined DB_NAME (
    echo "[ERROR] DB_NAME not found in .env file"
    pause
    exit /b 1
)
if not defined DB_PASSWORD (
    echo "[ERROR] DB_PASSWORD not found in .env file"
    pause
    exit /b 1
)

echo "        Host: %DB_HOST%"
echo "        Port: %DB_PORT%"
echo "        User: %DB_USER%"
echo "        Database: %DB_NAME%"
echo ""

where mysqldump >nul 2>&1
if errorlevel 1 (
    echo "[ERROR] mysqldump command not found"
    echo "        Please install MySQL client and add to PATH"
    echo ""
    echo "        Installation options:"
    echo "        1. Use Scoop (recommended):"
    echo "           scoop install mysql"
    echo "        2. Download MySQL Community Server:"
    echo "           https://dev.mysql.com/downloads/mysql/"
    echo ""
    pause
    exit /b 1
)

set "SQL_DIR=%PROJECT_ROOT%\api\sql"
if not exist "%SQL_DIR%" (
    echo "[INFO] Creating SQL directory: %SQL_DIR%"
    mkdir "%SQL_DIR%"
)

echo "=========================================="
echo "[START] Backing up database..."
echo "=========================================="
echo ""

mysqldump ^
    -h%DB_HOST% ^
    -P%DB_PORT% ^
    -u%DB_USER% ^
    -p%DB_PASSWORD% ^
    --databases %DB_NAME% ^
    --add-drop-database ^
    --add-drop-table ^
    --single-transaction ^
    --quick ^
    --set-charset ^
    --default-character-set=utf8mb4 ^
    --routines ^
    --events ^
    > "%OUTPUT_FILE%" 2>nul

if errorlevel 1 (
    echo "[ERROR] Database backup failed"
    echo ""
    echo "Please check:"
    echo "   1. Database configuration is correct"
    echo "   2. MySQL service is running"
    echo "   3. User has sufficient permissions"
    echo "   4. Database exists"
    echo ""
    echo "Test connection:"
    echo "   mysql -h%DB_HOST% -P%DB_PORT% -u%DB_USER% -p%DB_PASSWORD% -e \"SHOW DATABASES;\""
    echo ""
    pause
    exit /b 1
)

if exist "%OUTPUT_FILE%" (
    for %%A in ("%OUTPUT_FILE%") do set "FILE_SIZE=%%~zA"
    set /a FILE_SIZE_MB=!FILE_SIZE! / 1048576
    echo "[SUCCESS] Database backup completed!"
    echo "        Output: %OUTPUT_FILE%"
    echo "        Size: !FILE_SIZE_MB! MB"
    echo ""
    echo "[TIP] Restore command:"
    echo "        mysql -h%DB_HOST% -P%DB_PORT% -u%DB_USER% -p < %OUTPUT_FILE%"
    echo ""
) else (
    echo "[ERROR] Backup file not created"
    pause
    exit /b 1
)

endlocal
