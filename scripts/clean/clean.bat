@echo off
chcp 65001 >nul 2>&1

setlocal enabledelayedexpansion

echo "=========================================="
echo "RAG Workbench - Temp Files Cleaner"
echo "=========================================="
echo ""

set "SCRIPT_DIR=%~dp0"
pushd "%SCRIPT_DIR%..\.."
set "PROJECT_ROOT=%CD%"
popd
set "TEMP_DIR=%PROJECT_ROOT%\api\temp"

echo "[INFO] Project Root: %PROJECT_ROOT%"
echo "[INFO] Temp Directory: %TEMP_DIR%"
echo ""

set "SUBDIRS=original_document loaded_document chunked_document embedded_document vector_store_logs"

set cleaned_files=0

for %%s in (%SUBDIRS%) do (
    set "target_dir=%TEMP_DIR%\%%s"

    if not exist "!target_dir!" (
        echo "[WARN] Skip non-existent directory: %%s"
        goto :next_subdir
    )

    set file_count=0
    for /f %%a in ('dir /a-d /b "!target_dir!" 2^>nul ^| find /c /v ""') do set file_count=%%a

    if !file_count! equ 0 (
        echo "[SUCCESS] %%s/ - already empty"
        goto :next_subdir
    )

    echo "[CLEAN] Cleaning %%s/ - Files: !file_count!"

    del /q "!target_dir!\*" 2>nul

    for /d %%d in ("!target_dir!\*") do (
        rmdir /s /q "%%d" 2>nul
    )

    set /a cleaned_files+=!file_count!
    echo "[SUCCESS] Cleaned %%s/"

    :next_subdir
)

echo ""
echo "=========================================="
echo "[SUCCESS] Cleanup Completed"
echo "=========================================="
echo "Statistics:"
echo "  - Files cleaned: %cleaned_files%"
echo ""

echo "[INFO] Verifying directory structure:"
for %%s in (%SUBDIRS%) do (
    set "target_dir=%TEMP_DIR%\%%s"
    if exist "!target_dir!" (
        echo "  [OK] %%s/"
    ) else (
        echo "  [ERROR] %%s/ - directory not found"
    )
)

echo ""
echo "[SUCCESS] All temp files cleaned, directory structure preserved"
echo ""

endlocal
