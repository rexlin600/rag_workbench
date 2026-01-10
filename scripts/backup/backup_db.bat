@echo off
chcp 65001 >nul 2>&1
setlocal enabledelayedexpansion

echo ==========================================
echo RAG Workbench 数据库备份
echo ==========================================
echo ""

set "SCRIPT_DIR=%~dp0"
pushd "%SCRIPT_DIR%..\.."
set "PROJECT_ROOT=%CD%"
popd

set "ENV_FILE=%PROJECT_ROOT%\api\.env"
set "OUTPUT_FILE=%PROJECT_ROOT%\api\sql\rag_workbench.sql"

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

where mysqldump >nul 2>&1
if errorlevel 1 (
    echo 未找到 mysqldump 命令
    echo 请安装 MySQL 客户端工具
    pause
    exit /b 1
)

set "SQL_DIR=%PROJECT_ROOT%\api\sql"
if not exist "%SQL_DIR%" (
    mkdir "%SQL_DIR%"
)

echo 开始备份数据库...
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
    echo 数据库备份失败
    echo 请检查配置和连接
    pause
    exit /b 1
)

if exist "%OUTPUT_FILE%" (
    for %%A in ("%OUTPUT_FILE%") do set "FILE_SIZE=%%~zA"
    set /a FILE_SIZE_MB=!FILE_SIZE! / 1048576
    echo 备份完成！
    echo   输出文件: %OUTPUT_FILE%
    echo   文件大小: !FILE_SIZE_MB! MB
    echo ""
    echo 恢复命令:
    echo   mysql -h%DB_HOST% -P%DB_PORT% -u%DB_USER% -p ^< %OUTPUT_FILE%
    echo ""
) else (
    echo 备份文件未生成
    pause
    exit /b 1
)

endlocal
