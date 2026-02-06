@echo off
chcp 65001 >nul 2>&1
setlocal enabledelayedexpansion

echo ==========================================
echo RAG Workbench 数据库备份（PostgreSQL）
echo ==========================================
echo ""

set "SCRIPT_DIR=%~dp0"
pushd "%SCRIPT_DIR%..\.."
set "PROJECT_ROOT=%CD%"
popd

set "ENV_FILE=%PROJECT_ROOT%\api\.env"
set "OUTPUT_FILE=%PROJECT_ROOT%\api\sql\rag_workbench_backup.sql"

if not exist "%ENV_FILE%" (
    echo 未找到配置文件: %ENV_FILE%
    pause
    exit /b 1
)

echo 读取数据库配置...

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
    echo .env 中未找到 DB_HOST
    pause
    exit /b 1
)
if not defined DB_PORT (
    echo .env 中未找到 DB_PORT
    pause
    exit /b 1
)
if not defined DB_USER (
    echo .env 中未找到 DB_USER
    pause
    exit /b 1
)
if not defined DB_NAME (
    echo .env 中未找到 DB_NAME
    pause
    exit /b 1
)
if not defined DB_PASSWORD (
    echo .env 中未找到 DB_PASSWORD
    pause
    exit /b 1
)

echo   主机: %DB_HOST%
echo   端口: %DB_PORT%
echo   用户: %DB_USER%
echo   数据库: %DB_NAME%
echo ""

REM 查找 pg_dump 命令
set "PG_DUMP_CMD="
where pg_dump >nul 2>&1
if not errorlevel 1 (
    set "PG_DUMP_CMD=pg_dump"
) else (
    REM 尝试常见路径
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
    echo 未找到 pg_dump 命令
    echo 请安装 PostgreSQL 客户端工具
    echo.
    echo Windows 安装方式:
    echo   1. 下载 PostgreSQL 安装包: https://www.postgresql.org/download/windows/
    echo   2. 或使用 winget: winget install PostgreSQL.PostgreSQL
    echo.
    echo 或者在脚本中设置自定义路径
    pause
    exit /b 1
)

echo 使用 pg_dump: %PG_DUMP_CMD%
echo ""

set "SQL_DIR=%PROJECT_ROOT%\api\sql"
if not exist "%SQL_DIR%" (
    mkdir "%SQL_DIR%"
)

echo 开始备份数据库...
echo ""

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
    > "%OUTPUT_FILE%" 2>"%OUTPUT_FILE%.err"

set PGPASSWORD=

if errorlevel 1 (
    echo 数据库备份失败
    echo 错误信息:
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
    echo 备份完成！
    echo   输出文件: %OUTPUT_FILE%
    echo   文件大小: !FILE_SIZE_MB! MB
    echo.
    echo 恢复命令:
    echo   set PGPASSWORD=你的密码
    echo   psql -h %DB_HOST% -p %DB_PORT% -U %DB_USER% -d %DB_NAME% ^< 备份文件.sql
    echo.
    pause
) else (
    echo 备份文件未生成
    pause
    exit /b 1
)

endlocal
