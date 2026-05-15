@echo off
chcp 65001 >nul 2>&1
setlocal enabledelayedexpansion

echo ==========================================
echo RAG Workbench 临时文件清理
echo ==========================================
echo ""
echo 仅清理运行时 temp 目录下的临时文件。
echo 不会删除 tokenizer 缓存、日志或持久数据。
echo ""

set "SCRIPT_DIR=%~dp0"
pushd "%SCRIPT_DIR%..\.."
set "PROJECT_ROOT=%CD%"
popd
if defined RAGWB_CACHE_DIR (
    set "CACHE_DIR=%RAGWB_CACHE_DIR%"
) else if defined LOCALAPPDATA (
    set "CACHE_DIR=%LOCALAPPDATA%\RAG Workbench\Cache"
) else (
    set "CACHE_DIR=%USERPROFILE%\AppData\Local\RAG Workbench\Cache"
)
set "TEMP_DIR=%CACHE_DIR%\temp"

echo 项目根目录: %PROJECT_ROOT%
echo 缓存目录: %CACHE_DIR%
echo 临时目录: %TEMP_DIR%
echo ""

set "SUBDIRS=original_document loaded_document chunked_document embedded_document vector_store_logs"
set cleaned_files=0

for %%s in (%SUBDIRS%) do (
    set "target_dir=%TEMP_DIR%\%%s"

    if not exist "!target_dir!" (
        echo [跳过] %%s/ - 目录不存在
    ) else (
        for /f %%a in ('dir /a-d /b "!target_dir!" 2^>nul ^| find /c /v ""') do set file_count=%%a

        if !file_count! equ 0 (
            echo [OK] %%s/ - 已是空的
        ) else (
            echo [清理] %%s/ - 文件数: !file_count!
            del /q "!target_dir!\*" 2>nul
            for /d %%d in ("!target_dir!\*") do (
                rmdir /s /q "%%d" 2>nul
            )
            set /a cleaned_files+=!file_count!
            echo [完成] %%s/
        )
    )
)

echo ""
echo ==========================================
echo 清理完成！
echo ==========================================
echo ""
echo 清理文件数: %cleaned_files%
echo ""

echo 验证目录结构:
for %%s in (%SUBDIRS%) do (
    set "target_dir=%TEMP_DIR%\%%s"
    if exist "!target_dir!" (
        echo   [OK] %%s/
    ) else (
        echo   [错误] %%s/ - 目录不存在
    )
)

echo ""
echo 仅 temp 下的临时文件已清理，目录结构保持完整
echo ""

endlocal
