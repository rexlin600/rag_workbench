@echo off
chcp 65001 >nul 2>&1

setlocal enabledelayedexpansion

echo "=========================================="
echo "  RAG Workbench - 临时文件清理工具"
echo "=========================================="
echo ""

REM 获取脚本所在目录
set "SCRIPT_DIR=%~dp0"
REM 脚本在 scripts/windows/ 下，需要往上两级到达项目根目录
pushd "%SCRIPT_DIR%..\.."
set "PROJECT_ROOT=%CD%"
popd
set "TEMP_DIR=%PROJECT_ROOT%\api\temp"

echo "[信息] 项目根目录: %PROJECT_ROOT%"
echo "[信息] 临时文件目录: %TEMP_DIR%"
echo ""

REM 要清理的子目录列表
set "SUBDIRS=original_document loaded_document chunked_document embedded_document vector_store_logs"

REM 统计信息
set cleaned_files=0

REM 遍历每个子目录
for %%s in (%SUBDIRS%) do (
    set "target_dir=%TEMP_DIR%\%%s"

    REM 检查子目录是否存在
    if not exist "!target_dir!" (
        echo "[警告] 跳过不存在的目录: %%s"
        goto :next_subdir
    )

    REM 统计文件数量
    set file_count=0
    for /f %%a in ('dir /a-d /b "!target_dir!" 2^>nul ^| find /c /v ""') do set file_count=%%a

    if !file_count! equ 0 (
        echo "[成功] %%s/ - 已经是空的"
        goto :next_subdir
    )

    echo "[清理] 清理 %%s/ - 文件数: !file_count!"

    REM 清理文件（保留目录）
    del /q "!target_dir!\*" 2>nul

    REM 删除空目录（除了顶层目录本身）
    for /d %%d in ("!target_dir!\*") do (
        rmdir /s /q "%%d" 2>nul
    )

    set /a cleaned_files+=!file_count!
    echo "[成功] 已清理 %%s/"

    :next_subdir
)

echo ""
echo "=========================================="
echo "[成功] 清理完成！"
echo "=========================================="
echo "清理统计:"
echo "  - 清理文件数: %cleaned_files%"
echo ""

REM 验证目录结构是否完整
echo "[信息] 验证目录结构:"
for %%s in (%SUBDIRS%) do (
    set "target_dir=%TEMP_DIR%\%%s"
    if exist "!target_dir!" (
        echo "  [OK] %%s/"
    ) else (
        echo "  [错误] %%s/ - 目录不存在"
    )
)

echo ""
echo "[成功] 所有临时文件已清理，目录结构保持完整。"
echo ""
