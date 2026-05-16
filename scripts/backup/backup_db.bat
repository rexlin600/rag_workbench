@echo off
chcp 65001 >nul 2>&1
setlocal enabledelayedexpansion

echo ==========================================
echo RAG Workbench - Database Backup (PostgreSQL)
echo ==========================================
echo.

set "SCRIPT_DIR=%~dp0"
pushd "%SCRIPT_DIR%..\.."
set "PROJECT_ROOT=%CD%"
popd

set "ENV_FILE=%PROJECT_ROOT%\api\.env"
set "OUTPUT_FILE=%PROJECT_ROOT%\api\sql\rag_workbench_backup.sql"

if not exist "%ENV_FILE%" (
    echo [ERROR] Config file not found: %ENV_FILE%
    pause
    exit /b 1
)

echo Reading database config...

for /f "usebackq eol=# tokens=1,* delims==" %%a in ("%ENV_FILE%") do (
    if not "%%a"=="" set "%%a=%%b"
)

if not defined DB_HOST (
    echo [ERROR] DB_HOST not found in .env
    pause
    exit /b 1
)
if not defined DB_PORT (
    echo [ERROR] DB_PORT not found in .env
    pause
    exit /b 1
)
if not defined DB_USER (
    echo [ERROR] DB_USER not found in .env
    pause
    exit /b 1
)
if not defined DB_NAME (
    echo [ERROR] DB_NAME not found in .env
    pause
    exit /b 1
)
if not defined DB_PASSWORD (
    echo [ERROR] DB_PASSWORD not found in .env
    pause
    exit /b 1
)

echo   Host: %DB_HOST%
echo   Port: %DB_PORT%
echo   User: %DB_USER%
echo   Database: %DB_NAME%
echo.

REM Find pg_dump
set "PG_DUMP_CMD="
where pg_dump >nul 2>&1
if not errorlevel 1 (
    set "PG_DUMP_CMD=pg_dump"
) else (
    if exist "D:\Development\PostgreSQL\18\bin\pg_dump.exe" (
        set "PG_DUMP_CMD=D:\Development\PostgreSQL\18\bin\pg_dump.exe"
    ) else if exist "C:\Program Files\PostgreSQL\18\bin\pg_dump.exe" (
        set "PG_DUMP_CMD=C:\Program Files\PostgreSQL\18\bin\pg_dump.exe"
    ) else if exist "C:\Program Files\PostgreSQL\17\bin\pg_dump.exe" (
        set "PG_DUMP_CMD=C:\Program Files\PostgreSQL\17\bin\pg_dump.exe"
    ) else if exist "C:\Program Files\PostgreSQL\16\bin\pg_dump.exe" (
        set "PG_DUMP_CMD=C:\Program Files\PostgreSQL\16\bin\pg_dump.exe"
    )
)

if not defined PG_DUMP_CMD (
    echo [ERROR] pg_dump not found
    echo Please install PostgreSQL client tools
    echo.
    echo Windows install options:
    echo   1. Download: https://www.postgresql.org/download/windows/
    echo   2. Or use winget: winget install PostgreSQL.PostgreSQL
    pause
    exit /b 1
)

echo Using pg_dump: %PG_DUMP_CMD%
echo.

set "SQL_DIR=%PROJECT_ROOT%\api\sql"
if not exist "%SQL_DIR%" (
    mkdir "%SQL_DIR%"
)

echo Starting backup...
echo.
echo Excluded data tables (schema only):
echo   - chat_sessions, messages, message_retrieval_details
echo   - evaluation_tasks, evaluation_runs, evaluation_results
echo.

set PGPASSWORD=%DB_PASSWORD%

"%PG_DUMP_CMD%" ^
    -h %DB_HOST% ^
    -p %DB_PORT% ^
    -U %DB_USER% ^
    -d %DB_NAME% ^
    --clean ^
    --if-exists ^
    --column-inserts ^
    --no-owner ^
    --no-acl ^
    --format=plain ^
    --encoding=UTF8 ^
    --exclude-table-data=chat_sessions ^
    --exclude-table-data=messages ^
    --exclude-table-data=message_retrieval_details ^
    --exclude-table-data=evaluation_tasks ^
    --exclude-table-data=evaluation_runs ^
    --exclude-table-data=evaluation_results ^
    > "%OUTPUT_FILE%" 2>"%OUTPUT_FILE%.err"

set PGPASSWORD=

if errorlevel 1 (
    echo [ERROR] Backup failed
    echo Error output:
    type "%OUTPUT_FILE%.err"
    del "%OUTPUT_FILE%" 2>nul
    del "%OUTPUT_FILE%.err" 2>nul
    pause
    exit /b 1
)

if exist "%OUTPUT_FILE%.err" (
    del "%OUTPUT_FILE%.err" 2>nul
)

if exist "%OUTPUT_FILE%" (
    for %%A in ("%OUTPUT_FILE%") do set "FILE_SIZE=%%~zA"
    set /a FILE_SIZE_MB=!FILE_SIZE! / 1048576
    set /a FILE_SIZE_KB=!FILE_SIZE! / 1024
    echo Backup completed!
    if !FILE_SIZE_MB! gtr 0 (
        echo   Size: !FILE_SIZE_MB! MB
    ) else (
        echo   Size: !FILE_SIZE_KB! KB
    )
    echo   Output: %OUTPUT_FILE%
    echo.
    echo Restore command:
    echo   set PGPASSWORD=your_password
    echo   psql -h %DB_HOST% -p %DB_PORT% -U %DB_USER% -d %DB_NAME% ^< backup_file.sql
    echo.
    pause
) else (
    echo [ERROR] Backup file was not created
    pause
    exit /b 1
)

endlocal
